import { createServer } from "node:http";
import { mkdtemp, readdir, readFile, rm } from "node:fs/promises";
import { tmpdir } from "node:os";
import { spawn } from "node:child_process";
import { setTimeout as delay } from "node:timers/promises";
import { once } from "node:events";
import { join } from "node:path";
import { argv, platform } from "node:process";

const [dir, mode, browserPath] = argv.slice(2).filter((arg) => !arg.startsWith("--"));
const workload = argv.includes("--melee") ? "?melee" : argv.includes("--all") ? "?all" : "";
const variants = argv.find((arg) => arg.startsWith("--compare="))?.slice(10).split(",") ?? [];
const quick = argv.includes("--quick");
const long = argv.includes("--long");
if (quick && long) throw Error("Choose either --quick or --long");
const players = Number(argv.find((arg) => arg.startsWith("--players="))?.slice(10) ?? 4);
if (!Number.isInteger(players) || players < 3 || players > 36) throw Error("Expected 3..36 players");
if (!dir) throw Error("Pass a directory of Standard hill .red warriors");
const files = (await readdir(dir)).filter((f) => /\.red$/i.test(f)).sort((a, b) =>
  a.toLowerCase().localeCompare(b.toLowerCase())
).slice(0, quick ? 20 : 30);
if (files.length < 2) throw Error("Need at least two warriors");
const sources = await Promise.all(files.map((f) => readFile(join(dir, f), "utf8")));
const routes = new Map([["/corpus.json", [
  "application/json",
  JSON.stringify({ files, sources, variants, quick, long, players }),
]]]);
for (const name of variants) {
  if (!/^[a-z0-9-]+$/.test(name)) throw Error("Invalid variant name");
  const file = "exp-" + name + ".wasm";
  routes.set("/" + file, ["application/wasm", await readFile(new URL(file, import.meta.url))]);
}
for (
  const name of [
    "bench.html",
    "worker.mjs",
    "benchmark.mjs",
    "fighter-client.mjs",
    "amars.wasm",
    "exmars.wasm",
  ]
) {
  const type = name.endsWith(".wasm")
    ? "application/wasm"
    : name.endsWith(".mjs")
    ? "text/javascript"
    : "text/html";
  routes.set(name === "bench.html" ? "/" : "/" + name, [
    type,
    await readFile(new URL(name, import.meta.url)),
  ]);
}
if (mode && !["firefox", "chromium"].includes(mode)) throw Error("Expected firefox or chromium");
const result = Promise.withResolvers();
const server = createServer((req, res) => {
  const host = server.address().address + ":" + server.address().port;
  if (req.headers.host !== host) {
    return res.writeHead(404).end();
  }
  if (
    mode && req.method === "POST" && req.url === "/result" &&
    req.headers.origin === "http://" + host && req.headers["content-type"] === "application/json" &&
    Number(req.headers["content-length"]) <= 65536
  ) {
    let data = "";
    req.setEncoding("utf8");
    req.on("data", (chunk) => data += chunk);
    req.on("end", () => {
      res.writeHead(204).end();
      result.resolve(data);
    });
    return;
  }
  const route = routes.get(new URL(req.url, "http://" + host).pathname);
  if (!route) return res.writeHead(404).end();
  res.writeHead(200, {
    "Content-Type": route[0],
    "Cache-Control": "no-store",
    "Cross-Origin-Resource-Policy": "same-origin",
  }).end(route[1]);
});
server.listen(0, "127.0.0.1");
await once(server, "listening");
const url = "http://127.0.0.1:" + server.address().port + "/" + workload;
console.log(url);
if (mode) {
  const profile = await mkdtemp(join(tmpdir(), "amars-bench-"));
  const args = mode === "firefox"
    ? ["-headless", "-no-remote", "-profile", profile]
    : ["--headless", "--no-first-run", "--user-data-dir=" + profile];
  const executable = browserPath || mode + (platform === "win32" ? ".exe" : "");
  const timer = setTimeout(
    () => result.reject(Error("Browser timed out")),
    (150000 + variants.length * 80000) * (long ? 3 : 1),
  );
  let child;
  try {
    const target = new URL(url);
    target.searchParams.set("report", "1");
    child = spawn(executable, [...args, target.href], { windowsHide: true });
    child.on("error", result.reject);
    child.on("exit", (code) => result.reject(Error("Browser exited before reporting: " + code)));
    child.stderr.on("data", (chunk) => console.error(String(chunk).trim()));
    child.stdout.resume();
    const report = JSON.parse(await result.promise);
    console.log(report.browser);
    for (const line of report.lines) console.log(line);
    if (!report.ok) throw Error("Browser benchmark failed");
  } finally {
    clearTimeout(timer);
    server.close();
    if (child?.pid && child.exitCode === null && child.signalCode === null) {
      const done = once(child, "exit");
      child.kill();
      await done;
    }
    await removeProfile(profile);
  }
}

async function removeProfile(profile) {
  // On Windows browser subprocesses can hold profile files beyond parent exit.
  for (let attempt = 0;; attempt++) {
    try {
      await rm(profile, { recursive: true, force: true });
      break;
    } catch (error) {
      if (attempt >= 10 || !["EBUSY", "EPERM", "ENOTEMPTY"].includes(error.code)) {
        console.error("Could not remove temporary profile", profile);
        throw error;
      }
      await delay(200 * (attempt + 1));
    }
  }
}
