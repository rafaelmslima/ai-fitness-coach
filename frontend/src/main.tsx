import { StrictMode, useEffect, useRef, useSyncExternalStore } from "react";
import { createRoot } from "react-dom/client";
import { AppLayout } from "./layouts/AppLayout";
import { AnalysisPage } from "./pages/AnalysisPage";
import { ComponentsPage } from "./pages/ComponentsPage";
import { HomePage } from "./pages/HomePage";
import { LivePage } from "./pages/LivePage";
import "@fontsource-variable/inter";
import "./styles/tokens.css";
import "./styles/app.css";

const routes = {
  "/": { label: "Início", Page: HomePage },
  "/analise": { label: "Análise", Page: AnalysisPage },
  "/ao-vivo": { label: "Ao vivo (beta)", Page: LivePage },
  "/componentes": { label: "Componentes", Page: ComponentsPage },
} as const;

function subscribeToHash(onChange: () => void) {
  window.addEventListener("hashchange", onChange);
  return () => window.removeEventListener("hashchange", onChange);
}

function readHash() {
  return window.location.hash;
}

function App() {
  const hash = useSyncExternalStore(subscribeToHash, readHash);
  const [activePath, { label, Page }] =
    Object.entries(routes).find(([route]) => `#${route}` === hash) ?? ["/", routes["/"]];
  const content = useRef<HTMLElement>(null);
  const previousPath = useRef(activePath);

  useEffect(() => {
    document.title = `${label} | AI Fitness Coach`;
    if (previousPath.current !== activePath) {
      previousPath.current = activePath;
      content.current?.focus({ preventScroll: true });
      window.scrollTo(0, 0);
    }
  }, [label, activePath]);

  return (
    <AppLayout
      links={Object.entries(routes).map(([destination, route]) => ({
        href: `#${destination}`,
        label: route.label,
        current: destination === activePath,
      }))}
      contentRef={content}
    >
      <Page />
    </AppLayout>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
