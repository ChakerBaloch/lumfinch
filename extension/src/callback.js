// OpenAI's answer arrives here. It is handed to the side panel, which checks that it belongs to the sign-in it started.
const query = location.search;
history.replaceState(null, "", location.pathname);
chrome.runtime.sendMessage({ type: "chatgpt-callback", query }).catch(() => {
  document.getElementById("message").textContent = "The Lumfinch panel was closed. Open it again and choose Continue with ChatGPT.";
});
