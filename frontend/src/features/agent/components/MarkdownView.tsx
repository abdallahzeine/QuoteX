import {safeUrl} from "../safeUrl";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
export default function MarkdownView({ content }: { content: string }) {
  return (
    <div className="agent-markdown">
      <Markdown
        remarkPlugins={[remarkGfm]}
        skipHtml
        urlTransform={safeUrl}
        components={{
          img: () => null,
          a: ({ href, children }) => (
            <a
              href={href}
              {...(href && /^https?:/i.test(href)
                ? { target: "_blank", rel: "noopener noreferrer" }
                : {})}
            >
              {children}
            </a>
          ),
        }}
      >
        {content}
      </Markdown>
    </div>
  );
}
