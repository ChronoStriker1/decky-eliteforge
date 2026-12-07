import { definePlugin, routerHook } from "@decky/api";
import { FaGamepad } from "react-icons/fa";
import { FullPage } from "./components/FullPage";
import { QuickAccessPanel } from "./components/QuickAccessPanel";
import { EliteProvider } from "./state/EliteContext";

export default definePlugin(() => {
  routerHook.addRoute(
    "/eliteforge",
    () => (
      <EliteProvider>
        <FullPage />
      </EliteProvider>
    ),
    { exact: false }
  );

  return {
    name: "EliteForge",
    title: <div style={{ fontWeight: 700 }}>EliteForge</div>,
    content: (
      <EliteProvider>
        <QuickAccessPanel />
      </EliteProvider>
    ),
    icon: <FaGamepad />,
    onDismount() {
      routerHook.removeRoute("/eliteforge");
    },
  };
});
