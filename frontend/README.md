# Frontend

React + TypeScript (Vite) + Tailwind. Charts are hand-built SVG components in
`src/components/charts.tsx`.

```bash
npm install
npm run dev     # http://localhost:5173, proxies /api -> http://localhost:8000
npm run build   # type-check + production build to dist/
```

In production set `VITE_API_URL` to the deployed API's URL.
