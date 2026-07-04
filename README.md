# crimson-live-producer

Local-first master repository for migrated Crimson modules plus the first runnable product shell.

## App Layout

- `services/api`
  - local stdlib HTTP service
  - serves the API, the host dashboard, and the OBS overlay
- `apps/host-dashboard`
  - local operator input page
- `apps/obs-overlay`
  - browser-source overlay page for OBS
- `packages/visual_director`
  - adapter layer that turns one sentence into a content record, visual intent, placeholder card, and timeline entry

## Run The API

From the repo root:

```bash
python3 -m services.api.server --host 127.0.0.1 --port 8787
```

If you want a single remembered command from your Mac terminal, you can also run:

```bash
npm run start
```

`package.json` only wraps the same local Python server command. It does not use Vite, Next, Docker, or any container-only runtime.

Then open:

- Host dashboard: [http://127.0.0.1:8787/host-dashboard/](http://127.0.0.1:8787/host-dashboard/)
- OBS overlay: [http://127.0.0.1:8787/obs-overlay/](http://127.0.0.1:8787/obs-overlay/)

## Local Mac Terminal

Open Terminal and run exactly this from the project folder:

```bash
cd "/Users/allanodora/Documents/crimson content engine/crimson-live-producer"
python3 -m services.api.server --host 127.0.0.1 --port 8787
```

If it starts correctly, you should see:

- `Crimson Live Producer API running at http://127.0.0.1:8787`
- `Host dashboard: http://127.0.0.1:8787/host-dashboard/`
- `OBS overlay: http://127.0.0.1:8787/obs-overlay/`

Then open Chrome at:

```text
http://127.0.0.1:8787/host-dashboard/
```

## OBS Browser Source

Use this URL in OBS:

```text
http://127.0.0.1:8787/obs-overlay/
```

## Demo Flow

1. Type or speak a sentence in the host dashboard.
2. The API passes it through `packages/visual_director`.
3. The migrated modules are used to:
   - build a content record
   - classify visual intent
   - build visual search queries
4. A local placeholder card is selected.
5. The overlay payload is stored for the OBS route.
6. The session timeline is appended locally.

## Just Talk Mode V0

- Typed input still works through `POST /api/demo`.
- `Start Listening` prefers a local microphone path when `whisper-cli`, `ffmpeg`, and a local Whisper model are present.
- The dashboard checks `GET /api/transcription/status` and falls back to browser speech recognition only when the local backend is unavailable.
- Every finalized sentence goes through the same `packages/visual_director` pipeline.
- `Pause Auto` keeps pipeline processing and timeline logging active while freezing automatic overlay replacement.
- `Resume Auto` restores automatic overlay updates.
- `Clear Overlay` clears the current OBS browser-source payload without deleting the session timeline.

## Performance Endpoint

Use this local endpoint to inspect live-path timings and cache effectiveness:

```text
http://127.0.0.1:8787/api/health/performance
```

It reports:

- last input latency
- last transcription latency
- last visual-director latency
- last overlay write latency
- last timeline write latency
- cache hits and misses for decision and query reuse

## Smoke Test

Run the end-to-end smoke test:

```bash
python3 -m unittest tests.test_demo_pipeline
```

This verifies:

- input sentence
- `visual_director` output
- overlay payload storage
- timeline logging

## How To Run Before Stream

From the repo root:

```bash
./run-crimson.sh
```

That script:

- kills any old process on `127.0.0.1:8787`
- activates `.venv` if present
- loads `.env`
- starts the backend on `127.0.0.1:8787`

Open:

- Dashboard: [http://127.0.0.1:8787/host-dashboard/](http://127.0.0.1:8787/host-dashboard/)
- OBS overlay: [http://127.0.0.1:8787/obs-overlay/](http://127.0.0.1:8787/obs-overlay/)

Run the operational smoke test in a second terminal:

```bash
./smoke-crimson.sh
```

Voice Ask Mode:

- open the dashboard and leave `Voice Ask Mode` on for on-demand producer behavior
- or toggle it through the API with:

```bash
curl -sS -X POST http://127.0.0.1:8787/api/listening/settings \
  -H "Content-Type: application/json" \
  -d '{"voice_ask_mode":true}'
```

Live football:

- make sure `.env` includes `FOOTBALL_API_PROVIDER=api_football`
- make sure `.env` includes a valid `FOOTBALL_API_KEY`
- test provider status at [http://127.0.0.1:8787/api/live/status](http://127.0.0.1:8787/api/live/status)
- start a live match topic with a command like `we are watching Brazil vs Japan`

Strict source mode:

- `STRICT_SOURCE_MODE=true` means OBS only updates for reliable source-backed cards
- if no reliable source exists, Crimson keeps the previous good overlay and returns a dashboard notice instead
- snapshot or unknown fallbacks should not replace the overlay in normal live use

If no live fixture exists:

- `/api/live/status` should still show `api_football` as the selected provider
- sports score cards may be blocked by strict mode instead of inventing a fake result
- the smoke script treats “no live fixture available right now” as a clean skip, not a false pass on fake data

## Agent Bridge

Reusable bridge code lives in [tools/agent-bridge/README.md](/Users/allanodora/Documents/crimson%20content%20engine/crimson-live-producer/tools/agent-bridge/README.md).

Project-local state lives in `.agent-bridge/`.

Available npm aliases:

```bash
npm run bridge:init
npm run bridge:new -- "Task title"
npm run bridge:watch
npm run bridge:status
npm run bridge:result -- <task-id>
```
