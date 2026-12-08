const fs = require("node:fs");
const path = require("node:path");

const source = path.resolve(__dirname, "..", "static");
const destination = path.resolve(__dirname, "..", "public", "static");

fs.rmSync(destination, { recursive: true, force: true });

for (const asset of ["css/build.css", "js/app.js"]) {
  const target = path.join(destination, asset);
  fs.mkdirSync(path.dirname(target), { recursive: true });
  fs.copyFileSync(path.join(source, asset), target);
}
