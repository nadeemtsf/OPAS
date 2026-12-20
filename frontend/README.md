# OPAS frontend

React 19 + TypeScript + Vite single-page app that renders the debris catalog and
launch trajectories on a 3D globe (`react-globe.gl` / Three.js) and talks to the
OPAS FastAPI backend.

See the [root README](../README.md) for the full project overview.

## Scripts

| Command             | What it does                                   |
| ------------------- | ---------------------------------------------- |
| `npm run dev`       | Start the Vite dev server on `localhost:5173`  |
| `npm run build`     | Type-check (`tsc -b`) and build to `dist/`     |
| `npm run lint`      | Run ESLint                                     |
| `npm test`          | Run unit tests (`node --test`)                 |
| `npm run preview`   | Serve the production build locally             |

## Configuration

Copy `.env.example` to `.env.local` and adjust as needed:

| Variable        | Default                  | Description                 |
| --------------- | ------------------------ | --------------------------- |
| `VITE_API_URL`  | `http://localhost:8000`  | Base URL of the OPAS API    |
| `VITE_PERSISTENT_JOBS` | unset             | Set to `1` to run window searches as resumable server-side jobs |

## Structure

```
src/
├── App.tsx                 # Top-level state and globe wiring
├── components/             # Sidebars, status bar, banners, tooltips
├── hooks/                  # Globe sizing and instanced debris rendering
├── utils/                  # HTTP client, UTC launch-time helpers, window search
│                           # streaming, persistent jobs, report export
├── constants.ts            # API base URL, mission presets
└── types.ts                # Shared API types
```
