import { svelte } from "@sveltejs/vite-plugin-svelte";
import { defineConfig, type Plugin } from "vite";

/** Limits where the built page can load code from and send data to. */
const POLICY = [
  "default-src 'none'",
  "script-src 'self' 'wasm-unsafe-eval' https://accounts.google.com/gsi/client",
  "style-src 'self' https://accounts.google.com/gsi/style",
  "img-src 'self'",
  "connect-src 'self' https://www.googleapis.com/calendar/ https://oauth2.googleapis.com/revoke https://accounts.google.com/gsi/",
  "frame-src https://accounts.google.com/gsi/",
  "base-uri 'none'",
  "form-action 'none'",
].join("; ");

// Only for builds: the dev server needs inline scripts and websockets.
const contentSecurityPolicy: Plugin = {
  name: "content-security-policy",
  apply: "build",
  transformIndexHtml: () => [
    { tag: "meta", attrs: { "http-equiv": "Content-Security-Policy", content: POLICY }, injectTo: "head-prepend" },
  ],
};

/**
 * The Typst compiler creates a few placeholder functions from source text, which the policy above
 * forbids. Their source is fixed, so this swaps in the same functions written out. A new one after
 * an upgrade fails with its source in the message, and must be added here.
 */
const typstWithoutEval: Plugin = {
  name: "typst-without-eval",
  transform(code, id) {
    if (!/typst_ts_web_compiler\.mjs$/.test(id)) return;
    const functions = `
const placeholderFunctions = {
  "return 0": () => 0,
  "return true": () => true,
  "return path": (path) => path,
  "throw new Error('Dummy AccessModel, please initialize compiler with withAccessModel()')": () => {
    throw new Error("Files are not available.");
  },
  "throw new Error('Dummy Registry, please initialize compiler with withPackageRegistry()')": () => {
    throw new Error("Packages are not available.");
  },
};
function placeholderFunction(...source) {
  const found = placeholderFunctions[source.at(-1)];
  if (!found) throw new Error("Unknown Typst placeholder function: " + source.at(-1));
  return found;
}`;
    return { code: code.replaceAll("new Function(", "placeholderFunction(") + functions, map: null };
  },
};

export default defineConfig({
  // Relative paths let the site live at a domain root or under a path such as /bunnypsych/.
  base: "./",
  plugins: [svelte(), contentSecurityPolicy, typstWithoutEval],
  // Pre-bundling in development would skip the plugin above.
  optimizeDeps: { exclude: ["@myriaddreamin/typst-ts-web-compiler"] },
  server: { fs: { allow: [".."] } },
  build: { target: "es2022", assetsInlineLimit: 0 },
});
