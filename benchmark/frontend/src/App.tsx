import { useEffect, useState } from "react";
import { QuestionsView } from "./QuestionsView";
import { ResultsView } from "./ResultsView";
import { RunView } from "./RunView";

const TABS = [["run", "실행"], ["questions", "문항"], ["results", "결과"]] as const;

function readHash() {
  const [tab, id] = location.hash.replace(/^#\/?/, "").split("/");
  return { tab: TABS.some(([key]) => key === tab) ? tab : "run", id: Number(id) || null };
}

export function App() {
  const [route, setRoute] = useState(readHash);

  useEffect(() => {
    const update = () => setRoute(readHash());
    addEventListener("hashchange", update);
    return () => removeEventListener("hashchange", update);
  }, []);

  return (
    <>
      <header className="top">
        <h1>AI 벤치마크</h1>
        <nav aria-label="화면">
          {TABS.map(([key, label]) => <a key={key} href={`#/${key}`} aria-current={route.tab === key ? "page" : undefined}>{label}</a>)}
        </nav>
      </header>
      <main>
        {route.tab === "run" && <RunView />}
        {route.tab === "questions" && <QuestionsView />}
        {route.tab === "results" && <ResultsView runId={route.id} />}
      </main>
    </>
  );
}
