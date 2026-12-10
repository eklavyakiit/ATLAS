import { StrictMode, useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { createRoot } from "react-dom/client";
import cytoscape from "cytoscape";
import "./styles.css";

type Job = { id: string; url: string; status: "queued" | "running" | "ready" | "failed"; stage: string; snapshot: string | null; error: string | null };
type Node = { id: string; name: string; kind: string; path: string; line: number };
type Edge = { source_id: string; target_id: string; relationship_type: string; status: string; file_path: string; line_number: number | null };
type GraphData = { nodes: Node[]; edges: Edge[]; truncated: boolean };
type Repository = {
  id: string; url: string; name: string; commit: string; files: {path: string; lines: number}[];
  symbols: Node[]; stats: {files: number; symbols: number; relationships: number; parse_errors: number};
};
type Citation = { source_id: string; qualified_name: string; file_path: string; start_line: number; end_line: number };
type Answer = { answer: string; citations: Citation[]; insufficient_context: boolean };
type Turn = { question: string; answer?: Answer; error?: string };
type Source = { path: string; start?: number; end?: number };
type Settings = { configured: boolean; missing: string[]; sample: string };
type Tab = "chat" | "graph" | "source";

const sampleUrl = "https://github.com/eklavyakiit/mini_commerce";
const suggestions = ["Explain the architecture of this repository.", "Trace the main execution flow.", "Which modules depend on the entry points?", "Draft a technical overview with source references."];
const errorText = (error: unknown) => error instanceof Error ? error.message : "The request failed.";

async function api<T>(path: string, body?: object): Promise<T> {
  const response = await fetch("/api/" + path, body === undefined ? undefined : {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body),
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === "string" ? data.detail : "Check the information you entered and try again.");
  }
  return data as T;
}

function AnswerText({answer, open}: {answer: Answer; open: (source: Source) => void}) {
  const sources = new Map(answer.citations.map(citation => [citation.source_id, citation]));
  const cite = (citation: Citation) => open({
    path: citation.file_path, start: citation.start_line, end: citation.end_line,
  });
  return <>
    <div className="answer-text">{answer.answer.split(/(\[S\d+\])/g).map((part, i) => {
      const citation = sources.get(part.slice(1, -1));
      return citation
        ? <button className="cite" key={i} title={citation.file_path} onClick={() => cite(citation)}>{part}</button>
        : <span key={i}>{part}</span>;
    })}</div>
    {answer.insufficient_context && <p className="muted">The indexed evidence only supports a partial answer.</p>}
    {answer.citations.length > 0 && <div className="citations">
      {answer.citations.map(citation => <button key={citation.source_id} onClick={() => cite(citation)}>
        <span>{citation.source_id}</span> {citation.file_path}:{citation.start_line}–{citation.end_line}
      </button>)}
    </div>}
  </>;
}

function SourceBrowser({repo, selected, open}: {repo: Repository; selected: Source | null; open: (source: Source) => void}) {
  const [filter, setFilter] = useState("");
  const [content, setContent] = useState<{path: string; text: string} | null>(null);
  const [error, setError] = useState("");
  const highlight = useRef<HTMLDivElement | null>(null);
  useEffect(() => {
    if (!selected) return;
    let active = true;
    setError("");
    api<{content: string}>("repositories/" + repo.id + "/source?" + new URLSearchParams({path: selected.path}))
      .then(data => { if (active) setContent({path: selected.path, text: data.content}); })
      .catch(err => { if (active) setError(errorText(err)); });
    return () => { active = false; };
  }, [repo.id, selected?.path]);
  useEffect(() => { highlight.current?.scrollIntoView({block: "nearest"}); }, [content, selected]);
  const lines = content?.path === selected?.path ? content?.text.split(/\r?\n/) : undefined;
  if (lines?.at(-1) === "") lines.pop();
  const visible = repo.files.filter(file => file.path.toLowerCase().includes(filter.trim().toLowerCase()));
  return <div className="source-layout">
    <div className="files">
      <label htmlFor="file-filter">Files</label>
      <input id="file-filter" type="search" placeholder="Filter files" value={filter} onChange={e => setFilter(e.target.value)}/>
      {visible.map(file => <button key={file.path} title={file.path}
        className={selected?.path === file.path ? "selected" : ""}
        onClick={() => open({path: file.path})}>{file.path}</button>)}
      {!visible.length && <p className="muted">No matching files.</p>}
    </div>
    <div className="source-main">
      <h2>{selected?.path || "Select a source file"}</h2>
      {error ? <p role="alert" className="error">{error}</p> : selected && !lines && <p role="status">Loading source…</p>}
      {lines && <div className="source-lines" tabIndex={0} aria-label="Source code">
        {lines.map((line, i) => {
          const number = i + 1;
          const active = selected?.start && number >= selected.start && number <= (selected.end ?? selected.start);
          return <div className={active ? "line focus-line" : "line"} key={number}
            ref={number === selected?.start ? highlight : undefined}><span>{number}</span><code>{line}</code></div>;
        })}
      </div>}
    </div>
  </div>;
}

function Graph({repo, open}: {repo: Repository; open: (source: Source) => void}) {
  const [focus, setFocus] = useState("");
  const [direction, setDirection] = useState("both");
  const [depth, setDepth] = useState("2");
  const [result, setResult] = useState<GraphData | null>(null);
  const [error, setError] = useState("");
  const [activeNode, setActiveNode] = useState<Node | null>(null);
  const graphElement = useRef<HTMLDivElement | null>(null);
  const graphInstance = useRef<cytoscape.Core | null>(null);

  useEffect(() => {
    let active = true;
    setError("");
    setResult(null);
    setActiveNode(null);
    const params = new URLSearchParams({focus, direction, depth});
    api<GraphData>("repositories/" + repo.id + "/graph?" + params)
      .then(data => { if (active) setResult(data); })
      .catch(err => { if (active) setError(errorText(err)); });
    return () => { active = false; };
  }, [repo.id, focus, direction, depth]);

  useEffect(() => {
    if (!graphElement.current || !result?.nodes.length) return;
    const graph = cytoscape({
      container: graphElement.current,
      minZoom: 0.25, maxZoom: 4,
      elements: [
        ...result.nodes.map(node => ({data: {id: node.id, name: node.name, kind: node.kind}})),
        ...result.edges.map((edge, i) => ({data: {id: "edge-" + i, source: edge.source_id, target: edge.target_id, kind: edge.relationship_type, status: edge.status}})),
      ],
      layout: { name: "cose", animate: false, padding: 36 },
      style: [
        {selector: "node", style: {
          label: "data(name)", color: "#d7e3df", "font-size": 10, "text-wrap": "ellipsis", "text-max-width": "110px",
          "text-margin-y": 4, "background-color": "#68b9aa", width: 20, height: 20,
        }},
        {selector: 'node[kind = "file"]', style: {"background-color": "#ab9cf9", shape: "round-rectangle"}},
        {selector: 'node[kind = "class"]', style: {"background-color": "#edbc74", shape: "diamond"}},
        {selector: "node:selected", style: {"border-color": "#ffffff", "border-width": 2}},
        {selector: "edge", style: {
          width: 1, "line-color": "#56706d", "target-arrow-color": "#56706d",
          "target-arrow-shape": "triangle", "curve-style": "bezier",
        }},
        {selector: 'edge[status = "inferred"]', style: {"line-style": "dashed"}},
      ],
    });
    graphInstance.current = graph;
    graph.on("tap", "node", event => {
      setActiveNode(result.nodes.find(node => node.id === event.target.id()) || null);
    });
    return () => { graph.destroy(); graphInstance.current = null; };
  }, [result]);

  return <section className="graph-section">
    <div className="graph-controls">
      <label>Symbol or file<select aria-label="Symbol or file" value={focus} onChange={e => setFocus(e.target.value)}>
        <option value="">Repository overview</option>
        {repo.symbols.filter(node => node.kind !== "file").map(node => <option value={node.id} key={node.id}>{node.name} · {node.path}</option>)}
        {repo.files.map(file => <option value={"file:" + file.path} key={file.path}>{file.path}</option>)}
      </select></label>
      <label>Direction<select value={direction} disabled={!focus} onChange={e => setDirection(e.target.value)}>
        <option value="both">Both directions</option><option value="out">Dependencies</option><option value="in">Change impact</option>
      </select></label>
      <label>Depth<select value={depth} disabled={!focus} onChange={e => setDepth(e.target.value)}>
        <option>1</option><option>2</option><option>3</option>
      </select></label>
      <button onClick={() => graphInstance.current?.fit(undefined, 36)} disabled={!result}>Fit graph</button>
    </div>
    <div className="graph-frame">
      <div ref={graphElement} className="cy" aria-label="Interactive code dependency graph"/>
      {!result && <p className={error ? "error graph-message" : "graph-message"} role={error ? "alert" : "status"}>{error || "Loading dependency graph…"}</p>}
      {result && <div className="legend"><span>File</span><span>Class</span><span>Function</span></div>}
    </div>
    {activeNode && <div className="node-detail">
      <strong>{activeNode.name}</strong>
      <button onClick={() => open({path: activeNode.path, start: activeNode.line})}>Open source</button>
      <button onClick={() => setFocus(activeNode.id)} disabled={focus === activeNode.id}>Focus on this node</button>
    </div>}
    {result && <p className="muted">{result.nodes.length} nodes · {result.edges.length} relationships
      {result.truncated ? " · Partial view. Select a symbol or file to narrow the graph." : ""}
    </p>}
    {!!result?.edges.length && <details className="relationships"><summary>Inspect relationships and call sites</summary>
      {result.edges.map((edge, i) => {
        const names = new Map(result.nodes.map(node => [node.id, node.name]));
        return <div className="relationship" key={i}>
          <span>{names.get(edge.source_id)} <b>→</b> {names.get(edge.target_id)}<small>{edge.relationship_type} · {edge.status}</small></span>
          <button onClick={() => open({path: edge.file_path, start: edge.line_number || 1})}>View source</button>
        </div>;
      })}
    </details>}
  </section>;
}

function App() {
  const [settings, setSettings] = useState<Settings | null>(null);
  const [serverError, setServerError] = useState("");
  const [url, setUrl] = useState("");
  const [job, setJob] = useState<Job | null>(null);
  const [repo, setRepo] = useState<Repository | null>(null);
  const [tab, setTab] = useState<Tab>("chat");
  const [source, setSource] = useState<Source | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [question, setQuestion] = useState("");
  const [busy, setBusy] = useState(false);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState("");
  const generation = useRef(0);
  const latest = useRef<HTMLDivElement>(null);
  const busyRef = useRef(false);

  useEffect(() => {
    api<Settings>("status").then(setSettings).catch(err => setServerError(errorText(err)));
    const saved = sessionStorage.getItem("atlas-job");
    if (saved) api<Job>("jobs/" + saved).then(initial => {
      if (generation.current === 0) { setJob(initial); setUrl(initial.url); }
    }).catch(() => sessionStorage.removeItem("atlas-job"));
  }, []);

  useEffect(() => {
    if (!job) return;
    let stop = false;
    let timer: ReturnType<typeof setTimeout>;
    if (job.status === "ready" && job.snapshot) {
      api<Repository>("repositories/" + job.snapshot)
        .then(data => { if (!stop) setRepo(data); })
        .catch(err => { if (!stop) setError(errorText(err)); });
    } else if (job.status === "running" || job.status === "queued") {
      const poll = () => {
        timer = setTimeout(async () => {
          try {
            const next = await api<Job>("jobs/" + job.id);
            if (!stop) { setError(""); setJob(next); }
          } catch (err) {
            if (!stop) { setError(errorText(err)); poll(); }
          }
        }, 800);
      };
      poll();
    }
    return () => { stop = true; clearTimeout(timer); };
  }, [job]);

  useEffect(() => { if (turns.length && tab === "chat") latest.current?.scrollIntoView({block: "nearest"}); }, [turns, tab]);

  function reset() {
    generation.current += 1;
    busyRef.current = false;
    setBusy(false);
    setRepo(null);
    setJob(null);
    setStarting(false);
    setTurns([]);
    setQuestion("");
    setUrl("");
    setSource(null);
    setError("");
    setTab("chat");
    sessionStorage.removeItem("atlas-job");
  }

  async function start(value: string) {
    if (starting || !settings?.configured) return;
    reset();
    const request = generation.current;
    setUrl(value);
    setStarting(true);
    try {
      const next = await api<Job>("repositories", {url: value});
      if (request === generation.current) {
        setJob(next);
        sessionStorage.setItem("atlas-job", next.id);
      }
    } catch (err) {
      if (request === generation.current) setError(errorText(err));
    } finally {
      if (request === generation.current) setStarting(false);
    }
  }

  async function ask(text: string) {
    if (!repo || !text.trim() || busyRef.current) return;
    const request = generation.current;
    const index = turns.length;
    const context = turns.at(-1)?.question.slice(0, 600) || "";
    busyRef.current = true;
    setBusy(true);
    setQuestion("");
    setTurns(previous => [...previous, {question: text.trim()}]);
    try {
      const answer = await api<Answer>("repositories/" + repo.id + "/chat", {question: text.trim(), context});
      if (request === generation.current) setTurns(previous => previous.map((turn, i) => i === index ? {...turn, answer} : turn));
    } catch (err) {
      if (request === generation.current) setTurns(previous => previous.map((turn, i) => i === index ? {...turn, error: errorText(err)} : turn));
    } finally {
      if (request === generation.current) { busyRef.current = false; setBusy(false); }
    }
  }

  function open(target: Source) {
    setSource(target);
    setTab("source");
  }

  const submit = (event: FormEvent) => { event.preventDefault(); void start(url.trim()); };
  const indexing = starting || job?.status === "running" || job?.status === "queued" || (job?.status === "ready" && !repo);

  return <>
    <header className="masthead">
      <div className="brand"><span className="logo" aria-hidden="true">A</span><div>ATLAS<small>Codebase intelligence</small></div></div>
      {(repo || indexing) && <button onClick={reset}>+ New repository</button>}
    </header>
    {!repo ? <main className="landing">
      <div className="landing-inner">
        <h1>Ask your codebase.</h1>
        <p>Paste a GitHub repository to map its Python code, trace dependencies, and ask questions with source citations.</p>
        <form className="import-form" onSubmit={submit}>
          <label htmlFor="repo-url">Public GitHub repository</label>
          <div><input id="repo-url" type="url" value={url} placeholder="https://github.com/owner/repository"
            onChange={event => setUrl(event.target.value)} required maxLength={220} disabled={indexing}/>
            <button className="primary" type="submit" disabled={indexing || !settings?.configured}>Analyze repository <span aria-hidden="true">↗</span></button></div>
        </form>
        <button className="text-button" disabled={indexing || !settings?.configured}
          onClick={() => start(settings?.sample || sampleUrl)}>Try Mini Commerce</button>
        {!settings && !serverError && <p role="status" className="muted">Connecting to ATLAS…</p>}
        {settings && !settings.configured && <p role="alert" className="error">Set the server credentials in .env, then restart ATLAS. Missing: {settings.missing.join(", ")}.</p>}
        {serverError && <p role="alert" className="error">{serverError} Reload the page after starting the backend.</p>}
        {indexing && <div className="progress" role="status"><span className="spinner"/><div><strong>{job?.stage || "Submitting repository"}</strong><p>{job?.url || url}</p></div></div>}
        {(error || job?.error) && <p role="alert" className="error">{job?.error ? job.stage + " · " + job.error : error}</p>}
      </div>
    </main> : <main className="workspace">
      <div className="repo-header"><div><a href={repo.url} target="_blank" rel="noreferrer">{repo.name} ↗</a>
        <p>{repo.stats.files} files · {repo.stats.symbols} symbols · {repo.stats.relationships} relationships</p></div>
        <a className="commit" href={repo.url + "/commit/" + repo.commit} target="_blank" rel="noreferrer">Commit {repo.commit.slice(0, 7)}</a>
      </div>
      {repo.stats.parse_errors > 0 && <p className="muted">{repo.stats.parse_errors} Python file(s) could not be parsed. Their source is available in the file explorer.</p>}
      <nav className="tabs" aria-label="Repository views">
        <button aria-current={tab === "chat" ? "page" : undefined} onClick={() => setTab("chat")}>AI chat</button>
        <button aria-current={tab === "graph" ? "page" : undefined} onClick={() => setTab("graph")}>Dependency graph</button>
        <button aria-current={tab === "source" ? "page" : undefined} onClick={() => setTab("source")}>Source explorer</button>
      </nav>
      {tab === "chat" && <section className="chat">
        {!turns.length && <div className="chat-intro"><h1>Ask ATLAS</h1><p>Explore architecture, trace a call, or ask what a change could affect.</p>
          <div className="suggestions">{suggestions.map(prompt => <button key={prompt} onClick={() => ask(prompt)}>{prompt}</button>)}</div>
        </div>}
        {turns.map((turn, i) => <article className="turn" key={i}>
          <p className="question">{turn.question}</p>
          <div className="assistant"><strong>ATLAS</strong>
            {turn.answer ? <AnswerText answer={turn.answer} open={open}/>
              : <p role={turn.error ? "alert" : "status"} className={turn.error ? "error" : "muted"}>{turn.error || "Retrieving code and dependency evidence…"}</p>}
          </div>
        </article>)}
        <form className="composer" onSubmit={event => { event.preventDefault(); void ask(question); }}>
          <label htmlFor="question">Message ATLAS</label>
          <div><textarea id="question" rows={2} value={question} onChange={event => setQuestion(event.target.value)}
            placeholder="What calls this function?" maxLength={2200} required
            onKeyDown={event => { if (event.key === "Enter" && !event.shiftKey) { event.preventDefault(); void ask(question); }}}/>
            <button className="primary" type="submit" disabled={busy || !question.trim()}>Send ↑</button></div>
        </form>
        <div ref={latest}/>
      </section>}
      {tab === "graph" && <Graph repo={repo} open={open}/>}
      {tab === "source" && <SourceBrowser repo={repo} selected={source} open={open}/>}
    </main>}
  </>;
}

createRoot(document.getElementById("root")!).render(<StrictMode><App/></StrictMode>);
