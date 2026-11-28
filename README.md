# CAIRN — Coordinating Aid In Radio-silent Networks

> Satellite SOS helps people who can see the sky. CAIRN is for people who can't.

CAIRN is an offline rescue buddy for floods and earthquakes. A cheap wristband detects when someone stops moving or calls for help and broadcasts a Bluetooth beacon. A small fine-tuned language model on the rescuer's laptop triages every victim it can hear, talks to them through the band, and coordinates rescue teams. It needs no internet and no cell towers.

Built at **Big Berlin Hack 2026** (Tech: Europe, Berlin) for the **Distil Labs "Going Offline"** track.

*Work in progress during the hackathon. Setup, results and API documentation are completed before submission.*

## Why
In the 2021 Ahr valley flood in Germany, phone networks failed and emergency calls often couldn't get through, while dispatchers had to prioritise calls by hand. CAIRN keeps victims and rescuers connected when the network is gone, and takes routine coordination off overloaded humans.

## How it works
- **Victim watch** (ESP32-S3 AMOLED + heart-rate sensor): sensing, emergency UI, Bluetooth beacon, switches to Wi-Fi when a rescuer makes contact.
- **Rescuer phone:** a web app for push-to-talk, the ranked victim list and briefings.
- **Command laptop:** a distilled Coordinator model (Distil Labs) running locally with llama.cpp, plus the case store and dashboard.
- **When a network returns:** incident log sync (ClickHouse Cloud), official updates (Tavily), SMS (Vonage), cloud comparison (Gemini).

![Partner map](diagrams/partner_map.png)

## Setup
_TBD: firmware build, laptop backend, model download and conversion._ See `docs/HARDWARE.md` and `docs/MODELS.md` meanwhile.

Copy `.env.example` to `.env` and fill in your own keys.

## Tools and APIs used
Distil Labs, llama.cpp, Gradium, Tavily, Google Gemini (gemini-4-neon), ClickHouse, Arduino-ESP32, NimBLE-Arduino, Arduino_GFX. _Details TBD._
