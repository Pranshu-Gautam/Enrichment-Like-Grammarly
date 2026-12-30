import { cpSync, existsSync } from "node:fs";
import { resolve } from "node:path";
import { pathToFileURL } from "node:url";

const args = process.argv.slice(2);
function value(flag, fallback) { const i = args.indexOf(flag); return i >= 0 ? args[i + 1] : fallback; }
process.env.PORT = value("--port", process.env.PORT || "3000");
process.env.HOSTNAME = value("--hostname", "127.0.0.1");
const root = resolve(".next/standalone");
if (!existsSync(resolve(root, "server.js"))) throw new Error("Run npm run build before starting the console.");
cpSync(resolve(".next/static"), resolve(root, ".next/static"), { recursive: true });
await import(pathToFileURL(resolve(root, "server.js")).href);
