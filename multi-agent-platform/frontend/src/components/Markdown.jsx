import { Children, Fragment } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import MermaidDiagram from "./MermaidDiagram";

// Agent output is untrusted (LLM-generated): raw HTML is NOT rendered. The only HTML-ish construct
// we honour is "<br>" inside table cells (used by the planning agent): it is swapped for a private
// token before parsing and turned into a real line break when the cell renders.
const BR_TOKEN = "⁣BR⁣";

function withLineBreaks(children) {
  return Children.map(children, (child) => {
    if (typeof child !== "string" || !child.includes(BR_TOKEN)) return child;
    const parts = child.split(BR_TOKEN);
    return parts.map((p, i) => (
      <Fragment key={i}>
        {p}
        {i < parts.length - 1 && <br />}
      </Fragment>
    ));
  });
}

const components = {
  td: ({ children, node, ...props }) => <td {...props}>{withLineBreaks(children)}</td>,
  code: ({ className, children, node, ...props }) => {
    if (/language-mermaid/.test(className || "")) return <MermaidDiagram code={String(children).trim()} />;
    return (
      <code className={className} {...props}>
        {children}
      </code>
    );
  },
  pre: ({ children, node, ...props }) => {
    // Mermaid blocks render their own container, don't wrap them in <pre>.
    const child = Children.toArray(children)[0];
    if (child?.props?.className && /language-mermaid/.test(child.props.className)) return <>{children}</>;
    return <pre {...props}>{children}</pre>;
  },
  a: ({ children, node, ...props }) => (
    <a {...props} target="_blank" rel="noreferrer noopener" className="text-indigo-600 underline">
      {children}
    </a>
  ),
};

export default function Markdown({ children, className = "" }) {
  return (
    <div className={`markdown ${className}`}>
      <ReactMarkdown remarkPlugins={[remarkGfm]} components={components} skipHtml>
        {(children || "").replace(/<br\s*\/?>/gi, BR_TOKEN)}
      </ReactMarkdown>
    </div>
  );
}
