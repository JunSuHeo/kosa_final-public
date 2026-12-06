// Fixture bundle speaking the studio-screen v1 protocol (docs/source-ui-runtime.md), without a real build.
const post = (message) => parent.postMessage(message, "*");
const broken = location.pathname.includes("/broken/");
const brokenList = location.pathname.includes("/broken-list/");
addEventListener("message", (event) => {
  const message = event.data;
  if (event.source !== parent || message?.type !== "studio-screen" || ![1,2].includes(message.version)) return;
  if (broken || (brokenList && message.screen.id === "screen-list")) return post({ type: "studio-error", message: "fixture render failure" });
  const root = document.getElementById("root");
  root.replaceChildren();
  const heading = document.createElement("h1");
  heading.textContent = `${message.variant}:${message.screen.title}`;
  root.append(heading);
  for (const block of message.screen.blocks.filter((b) => b.target_screen_id)) {
    const button = document.createElement("button");
    button.textContent = block.label;
    button.onclick = () => post({ type: "studio-navigate", screenId: block.target_screen_id });
    root.append(button);
  }
  post({ type: "studio-rendered", screenId: message.screen.id });
});
post({ type: "studio-ready" });