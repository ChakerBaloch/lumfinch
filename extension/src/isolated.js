// A sandboxed page (see "sandbox" in manifest.json) for the small programs that an AI writes. Chrome gives it no access to the
// extension's storage, sign-ins or pages, and its rules allow no network. The panel hands it the few files it needs. The program
// itself runs in a worker, so that an endless loop does not freeze the panel.
let worker;
onmessage = ({ data, source }) => {
  if (source !== parent) return;
  if (!data.files) return worker?.postMessage(data);
  worker = new Worker(URL.createObjectURL(new Blob([data.files["isolated.worker.js"]], { type: "text/javascript" })));     // a page without an origin may not start module workers
  worker.onmessage = (e) => parent.postMessage(e.data, "*");
  worker.onerror = (e) => parent.postMessage({ failed: e.message || "a part of the extension could not start" }, "*");
  worker.postMessage(data);
};
