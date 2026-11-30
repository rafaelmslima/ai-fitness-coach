import { StrictMode, type ComponentType, useEffect, useRef, useSyncExternalStore } from "react";
import { createRoot } from "react-dom/client";
import { AppLayout } from "./layouts/AppLayout";
import { AnalysisPage } from "./pages/AnalysisPage";
import { ComponentsPage } from "./pages/ComponentsPage";
import { HomePage } from "./pages/HomePage";
import { LivePage } from "./pages/LivePage";
import "@fontsource-variable/inter";
import "./styles/tokens.css";
import "./styles/app.css";

type Route = { label: string; Page: ComponentType };

const routes: Record<string, Route> = {
  "/": { label: "Início", Page: HomePage },
  "/analise": { label: "Análise", Page: AnalysisPage },
  "/ao-vivo": { label: "Ao vivo (beta)", Page: LivePage },
};

// Catálogo do design system: rota acessível só em desenvolvimento e fora do menu.
const hiddenRoutes: Record<string, Route> = import.meta.env.DEV
  ? { "/componentes": { label: "Componentes", Page: ComponentsPage } }
  : {};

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
    Object.entries({ ...routes, ...hiddenRoutes }).find(([route]) => `#${route}` === hash) ?? ["/", routes["/"]];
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
