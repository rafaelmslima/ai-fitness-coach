import type { ReactNode, Ref } from "react";
import { Moon, Sun } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useTheme } from "@/hooks/useTheme";

interface AppLayoutProps {
  links: { href: string; label: string; current: boolean }[];
  contentRef: Ref<HTMLElement>;
  children: ReactNode;
}

// Leitura direta para não acoplar o shell ao cliente HTTP.
const isDemo = import.meta.env.VITE_ANALYSIS_MODE === "demo";

export function AppLayout({ links, contentRef, children }: AppLayoutProps) {
  const { theme, setTheme } = useTheme();
  const nextTheme = theme === "dark" ? "light" : "dark";

  return (
    <div className="app-shell">
      <a className="skip-link" href="#conteudo" onClick={(event) => {
        // O roteador usa o hash; foca o conteúdo sem trocar de rota.
        event.preventDefault();
        document.getElementById("conteudo")?.focus();
      }}>
        Pular para o conteúdo
      </a>
      <header className="app-header">
        <div className="app-header__inner">
          <a className="app-brand" href="#/">
            <span className="app-brand__mark" aria-hidden="true">
              <i /><i /><i />
            </span>
            AI Fitness Coach
          </a>
          {isDemo && <Badge variant="outline" className="app-demo">Demonstração</Badge>}
          <nav aria-label="Navegação principal">
            <ul className="app-nav">
              {links.map(({ href, label, current }) => (
                <li key={href}>
                  <a href={href} aria-current={current ? "page" : undefined}>
                    {label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            className="app-theme"
            aria-label={nextTheme === "light" ? "Usar tema claro" : "Usar tema escuro"}
            title={nextTheme === "light" ? "Usar tema claro" : "Usar tema escuro"}
            onClick={() => setTheme(nextTheme)}
          >
            {nextTheme === "light" ? <Sun aria-hidden="true" /> : <Moon aria-hidden="true" />}
          </Button>
        </div>
      </header>
      <main id="conteudo" className="app-content" ref={contentRef} tabIndex={-1}>
        {children}
      </main>
      <footer className="app-footer">
        <p>Projeto acadêmico. Não avalia postura nem substitui orientação profissional.</p>
      </footer>
    </div>
  );
}
