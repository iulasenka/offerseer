// Fails with a clear message when Node is too old for the UI toolchain (Vite 8 needs 22.12+).
const [major, minor] = process.versions.node.split(".").map(Number);
if (major < 22 || (major === 22 && minor < 12)) {
  console.error(
    `\nOfferSeer needs Node.js 22.12 or newer (26 LTS recommended). This shell has ${process.version}.\n` +
      "Install it with nvm (no sudo needed):  nvm install 26 && nvm use 26\n" +
      "Then reinstall the UI packages:         cd app/frontend && npm ci\n" +
      "See README.md, \"Linux workstation\".\n",
  );
  process.exit(1);
}
