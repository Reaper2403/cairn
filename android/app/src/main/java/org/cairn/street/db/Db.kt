package org.cairn.street.db

import android.content.Context
import androidx.room.*

@Entity(tableName = "outbox")
data class OutboxRow(
    @PrimaryKey val id: String,
    val type: String,
    val json: String,          // full envelope without seq (seq is stamped at send)
    val createdMs: Long,
    val evtName: String?,
    val attempts: Int = 0,
)

/** One row per (watch, update_id) already shown: PHONE §11 S14 "once", persisted across restarts. */
@Entity(tableName = "update_sent", primaryKeys = ["watch", "updateId"])
data class UpdateSent(val watch: String, val updateId: String, val sentMs: Long)

@Entity(tableName = "updates")
data class OfficialUpdate(@PrimaryKey val updateId: String, val kind: String, val text: String, val source: String?, val expiresTs: Long?)

@Dao
interface OutboxDao {
    @Query("SELECT * FROM outbox ORDER BY createdMs") suspend fun all(): List<OutboxRow>
    @Query("SELECT COUNT(*) FROM outbox") suspend fun count(): Int
    @Insert(onConflict = OnConflictStrategy.REPLACE) suspend fun put(r: OutboxRow)
    @Query("DELETE FROM outbox WHERE id = :id") suspend fun delete(id: String)
    @Query("DELETE FROM outbox WHERE id IN (:ids)") suspend fun deleteAll(ids: List<String>)
}

@Dao
interface UpdateDao {
    @Query("SELECT * FROM updates") suspend fun all(): List<OfficialUpdate>
    @Insert(onConflict = OnConflictStrategy.REPLACE) suspend fun put(u: OfficialUpdate)
    @Query("SELECT COUNT(*) FROM update_sent WHERE watch = :w AND updateId = :u") suspend fun sentCount(w: String, u: String): Int
    @Insert(onConflict = OnConflictStrategy.IGNORE) suspend fun markSent(s: UpdateSent)
}

@Database(entities = [OutboxRow::class, UpdateSent::class, OfficialUpdate::class], version = 1, exportSchema = false)
abstract class CairnDb : RoomDatabase() {
    abstract fun outbox(): OutboxDao
    abstract fun updates(): UpdateDao
    companion object {
        fun open(ctx: Context) = Room.databaseBuilder(ctx, CairnDb::class.java, "cairn.db").fallbackToDestructiveMigration(true).build()
    }
}
