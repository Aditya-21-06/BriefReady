# BriefReady frontend

React and Vite client for the BriefReady API.

## API configuration

Set `VITE_API_BASE_URL` to the deployed backend origin before building the frontend, such as `https://api.briefready.example`. This value is public and is embedded in the browser bundle; never put credentials or secrets in any `VITE_*` variable. Local Vite development defaults to `http://127.0.0.1:8000`. Production without the variable uses the current origin, so separate frontend/backend hosting must configure it.

## Local Windows PowerShell

```powershell
Set-Location C:\Users\ADITY\Downloads\Brief_Ready_Real\frontend
npm.cmd install
npm.cmd run dev
```

## Production build

Set the public `VITE_API_BASE_URL`, then run:

```powershell
npm.cmd run build
```

Publish the generated `dist` directory as a static site. Configure the backend CORS allowlist with the exact deployed frontend origin.
