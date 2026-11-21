import type { ReactNode, Ref } from "react";

interface AppLayoutProps {
  links: { href: string; label: string; current: boolean }[];
  contentRef: Ref<HTMLElement>;
  children: ReactNode;
}

export function AppLayout({ links, contentRef, children }: AppLayoutProps) {
  return (
    <>
      <header className="app-header">
        <div className="app-header__inner">
          <a className="app-brand" href="#/">AI Fitness Coach</a>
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
        </div>
      </header>
      <main className="app-content" ref={contentRef} tabIndex={-1}>
        {children}
      </main>
    </>
  );
}
