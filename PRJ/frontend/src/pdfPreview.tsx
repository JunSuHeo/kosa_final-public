import { createRoot } from "react-dom/client";
import { Canvas } from "./Documents";
import { WirePage } from "./Wireframes";
import type { Screen, Snapshot } from "./types";
import "@xyflow/react/dist/style.css";
import "./styles.css";
import "./hplan.css";

type Preview = { kind: "flow"; flow: Snapshot["flow"] } |
  { kind: "screen"; screen: Screen; designProfile: Snapshot["design_profile"] };

declare global {
  interface Window { renderPlanPdfPreview: (preview: Preview) => void }
}

const element = document.getElementById("root")!;
const root = createRoot(element);
window.renderPlanPdfPreview = (preview) => {
  root.render(preview.kind === "flow"
    ? <div style={{ width: 1280, height: 720 }}>
      <Canvas snapshot={{ flow: preview.flow } as Snapshot} mode="flow"
        selected={null} onSelect={() => {}} editing={false} update={() => {}} />
    </div>
    : <WirePage screen={preview.screen} designProfile={preview.designProfile} />);
};
