# UDP Heartbeat Monitor demo

[Open the public demo](https://udp-heartbeat-monitor.vercel.app/)

Choose **Drop 3 packets** during steady traffic. After four seconds of silence, three detectors will have raised false alarms. The next heartbeat restores them. The five-second detector stays online. Choose **Stop device** to compare the first detection delays after the simulated stop. An in-flight packet can reset a timer. Detectors that were already offline are labeled separately. Restart clears the measured delays and reset also clears the cumulative alert counts.

The adaptive note reports the actual timeout change at recovery. With jitter, it compares against the start of the interaction or the last reported adjustment. A change of 0.25 seconds triggers the first explanation and 0.5 seconds triggers subsequent updates. These thresholds affect the explanation only.

The results use fixed scales across settings, from 0 to 25 false alerts per device-minute, 0 to 12 seconds of median delay and 0 to 8 packets per second. Each finding refers to the selected Python experiment.

## Run locally

Use Node 22.14 or newer and run these commands from this directory.

```sh
npm ci
npm run dev
```

The Vite app imports the original aggregate CSVs from `../results/final/` at build time. Keep the demo in the project checkout. The production build in `dist/` is self-contained.

## Verification

```sh
npm test
npm run build
npx playwright install chromium
npm run test:ui
```

With Google Chrome installed, use `CHROME_CHANNEL=chrome npm run test:ui` to skip the Chromium download. To check a deployed copy, set `DEMO_URL` to its URL for the same test.

The model tests replay the committed packet traces against all 1,440 Python summaries. The browser checks exercise keyboard controls, loss, jitter, stopping, restarting, responsive layouts, reduced motion and the chart values for each network condition and interval.

## How the simulation works

The browser runs a TypeScript version of the Python detectors on one simulated device with one heartbeat per second. The animation starts after 12 seconds of warm-up. An unimpeded packet takes 0.86 seconds to cross the diagram. Jitter adds a repeatable pattern of delays up to two seconds. Expiry precedes arrival at an equal timestamp. A new session resets the adaptive history.

The results section displays the Python experiments independently of this interactive simulation. Use the [Python project](../README.md) to run the original UDP monitor on your network.

## Deployment

The standalone Vercel project is `udp-heartbeat-monitor`. It hosts the contents of `dist/` only. Rebuild before deploying updates. The deployment is independent of the portfolio website and does not update automatically from GitHub.
