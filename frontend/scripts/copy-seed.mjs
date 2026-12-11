import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const src = path.resolve(__dirname, "../../seed/demo-data.json");
const dst = path.resolve(__dirname, "../src/lib/generated-seed.json");

if (!fs.existsSync(src)) {
  console.error(`copy-seed: missing source seed at ${src}`);
  process.exit(1);
}

fs.mkdirSync(path.dirname(dst), { recursive: true });
fs.copyFileSync(src, dst);
console.log(`copy-seed: copied ${src} -> ${dst}`);
