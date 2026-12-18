import { Outlet } from "react-router";

// Page frame: header on top, the current page in the middle, footer at the bottom.
export function Layout() {
  return (
    <div className="layout">
      <header className="header">AskIITJ</header>
      <main className="main">
        <Outlet />
      </main>
      <footer className="footer">Unofficial student project</footer>
    </div>
  );
}
