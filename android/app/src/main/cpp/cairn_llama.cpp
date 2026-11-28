// JNI bridge for the on-device Interpreter (PHONE.md S12). One model, one context, one sequence.
// The fixed system prompt is processed once; its sequence state is saved and restored before each call,
// which also works for recurrent/hybrid layers where positional cache trimming does not.
#include <jni.h>
#include <android/log.h>
#include <string>
#include <vector>
#include <mutex>
#include "llama.h"

#define LOGI(...) __android_log_print(ANDROID_LOG_INFO, "CAIRN", __VA_ARGS__)

struct Engine {
    llama_model *model = nullptr;
    llama_context *ctx = nullptr;
    const llama_vocab *vocab = nullptr;
    llama_batch_ext *batch = nullptr;
    std::vector<uint8_t> prefixState;
    int prefixLen = 0;
    std::mutex mu;
};

static std::vector<llama_token> tokenize(const llama_vocab *v, const std::string &s, bool special) {
    int n = -llama_tokenize(v, s.c_str(), (int)s.size(), nullptr, 0, false, special);
    std::vector<llama_token> t(n);
    llama_tokenize(v, s.c_str(), (int)s.size(), t.data(), n, false, special);
    return t;
}

// Decode tokens starting at pos, in chunks of n_batch. Logits only for the last token.
static bool decodeTokens(Engine *e, const std::vector<llama_token> &toks, int pos) {
    int nb = (int)llama_n_batch(e->ctx);
    for (size_t i = 0; i < toks.size(); i += nb) {
        llama_batch_ext_clear(e->batch);
        size_t end = std::min(toks.size(), i + nb);
        for (size_t j = i; j < end; j++) {
            int idx = llama_batch_ext_add_token(e->batch, 0, toks[j]);
            llama_pos p = pos + (llama_pos)j;
            llama_batch_ext_set_pos(e->batch, idx, &p);
        }
        if (end == toks.size()) llama_batch_ext_set_output_logits(e->batch, (int)(end - i - 1), true);
        if (llama_process(e->ctx, LLAMA_PROCESS_TYPE_DECODE, e->batch)) return false;
    }
    return true;
}

static std::string jstr(JNIEnv *env, jstring s) {
    const char *c = env->GetStringUTFChars(s, nullptr);
    std::string r(c); env->ReleaseStringUTFChars(s, c); return r;
}

extern "C" JNIEXPORT jlong JNICALL
Java_org_cairn_street_logic_LlamaBridge_nativeLoad(JNIEnv *env, jobject, jstring path, jstring prefix, jint nCtx, jint nThreads) {
    llama_backend_init();
    auto *e = new Engine();
    auto mp = llama_model_default_params();
    e->model = llama_model_load_from_file(jstr(env, path).c_str(), mp);
    if (!e->model) { delete e; return 0; }
    auto cp = llama_context_default_params();
    cp.n_ctx = nCtx; cp.n_batch = 512; cp.n_ubatch = 512;
    cp.n_threads = nThreads; cp.n_threads_batch = nThreads;
    e->ctx = llama_init_from_model(e->model, cp);
    if (!e->ctx) { llama_model_free(e->model); delete e; return 0; }
    e->vocab = llama_model_get_vocab(e->model);
    e->batch = llama_batch_ext_init(e->ctx);
    auto toks = tokenize(e->vocab, jstr(env, prefix), true);
    if (!decodeTokens(e, toks, 0)) { LOGI("llama: prefix decode failed"); return (jlong)e; }
    e->prefixLen = (int)toks.size();
    e->prefixState.resize(llama_state_seq_get_size(e->ctx, 0));
    llama_state_seq_get_data(e->ctx, e->prefixState.data(), e->prefixState.size(), 0);
    LOGI("llama: loaded, prefix %d tokens, state %zu bytes, threads %d", e->prefixLen, e->prefixState.size(), nThreads);
    return (jlong)e;
}

extern "C" JNIEXPORT jstring JNICALL
Java_org_cairn_street_logic_LlamaBridge_nativeGenerate(JNIEnv *env, jobject, jlong h, jstring suffix, jint maxTokens, jfloat temp, jint seed) {
    auto *e = (Engine *)h;
    std::lock_guard<std::mutex> lock(e->mu);
    llama_memory_clear(llama_get_memory(e->ctx), true);
    if (e->prefixState.empty() || !llama_state_seq_set_data(e->ctx, e->prefixState.data(), e->prefixState.size(), 0))
        return env->NewStringUTF("");
    auto toks = tokenize(e->vocab, jstr(env, suffix), true);
    if (!decodeTokens(e, toks, e->prefixLen)) return env->NewStringUTF("");
    auto sp = llama_sampler_chain_default_params();
    llama_sampler *smpl = llama_sampler_chain_init(sp);
    if (temp <= 0) llama_sampler_chain_add(smpl, llama_sampler_init_greedy());
    else { llama_sampler_chain_add(smpl, llama_sampler_init_temp(temp)); llama_sampler_chain_add(smpl, llama_sampler_init_dist((uint32_t)seed)); }
    std::string out;
    int pos = e->prefixLen + (int)toks.size();
    for (int i = 0; i < maxTokens; i++) {
        llama_token t = llama_sampler_sample(smpl, e->ctx, -1);
        if (llama_vocab_is_eog(e->vocab, t)) break;
        char buf[256];
        int n = llama_token_to_piece(e->vocab, t, buf, sizeof buf, 0, false);
        if (n > 0) out.append(buf, n);
        if (out.find("<|im_end|>") != std::string::npos) break;
        std::vector<llama_token> one{t};
        if (!decodeTokens(e, one, pos++)) break;
    }
    llama_sampler_free(smpl);
    return env->NewStringUTF(out.c_str());
}

extern "C" JNIEXPORT void JNICALL
Java_org_cairn_street_logic_LlamaBridge_nativeFree(JNIEnv *, jobject, jlong h) {
    auto *e = (Engine *)h;
    if (!e) return;
    if (e->batch) llama_batch_ext_free(e->batch);
    if (e->ctx) llama_free(e->ctx);
    if (e->model) llama_model_free(e->model);
    delete e;
}
