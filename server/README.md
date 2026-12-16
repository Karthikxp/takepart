# TakePart stamp server (test build)

The stamp engine only: upload a photo, get a stamp, re-frame it. No sign-in, no database,
no presence check. For local testing of the iOS app's **Your Trails** tab; don't expose it to the internet.

```sh
cd server
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn app:app --host 0.0.0.0 --port 8000
```

The simulator reaches it at `http://localhost:8000` (the app's default). On a real phone, enter
`http://<your-Mac's-Wi-Fi-IP>:8000` in the Stamp server field at the bottom of Your Trails.

| Endpoint | What it does |
|---|---|
| `POST /stamps` | multipart: `photo` (required), `title`, `subtitle`, `caption`, `handle` -> stamp JSON |
| `GET /stamps/{id}/image?frame=&palette=` | the rendered stamp as JPEG (cached after the first render) |
| `GET /stamps/{id}` | stamp JSON |
| `GET /frames` | frames (collector, panels, postage, film, polaroid, ticket) and palettes |

Stamps are kept in `server/data/`; delete it to start over. `stampgen.py`, `frames.py` and `fonts/`
are copied unchanged from the full TakePart backend.
