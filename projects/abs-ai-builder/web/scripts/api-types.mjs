import { spawnSync } from "node:child_process";
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import openapiTS, { astToString } from "openapi-typescript";

const outputDir = new URL("../src/lib/generated/", import.meta.url);
const output = new URL("api.d.ts", outputDir);
const schema = spawnSync("uv", [
  "--directory", "../backend", "run", "--locked", "python", "-m", "abs_builder.api.export_schema",
], { encoding: "utf8", env: { ...process.env, ABS_VALIDATION_ONLY: "1", ABS_ENABLE_NOCODB_WRITE: "0" } });
if (schema.status !== 0) {
  console.error("FastAPI schema export failed.");
  if (schema.stderr) process.stderr.write(schema.stderr);
  process.exit(1);
}

const content = "// Generated from FastAPI OpenAPI. Run npm run api:generate to update.\n"
  + astToString(await openapiTS(JSON.parse(schema.stdout)));
if (process.argv.includes("--check")) {
  if (readFileSync(output, "utf8") !== content) {
    console.error("Web API types have drifted. Run npm run api:generate.");
    process.exit(1);
  }
} else {
  mkdirSync(outputDir, { recursive: true });
  writeFileSync(output, content, "utf8");
}

