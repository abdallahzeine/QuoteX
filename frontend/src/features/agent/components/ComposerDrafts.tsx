import { useEffect, useRef } from "react";
import { useAui, useAuiState } from "@assistant-ui/react";

// The composer text belongs to the conversation it was typed in: switching conversations keeps
// each draft and restores it on the way back. Renders nothing.
export default function ComposerDrafts({ selected }: { selected: number | null }) {
  const aui = useAui();
  const text = useAuiState(s => s.composer.text);
  // The runtime has switched to the conversation the page selected (it clears the composer when it does).
  const switched = useAuiState(s => s.threads.mainThreadId === (selected === null ? s.threads.mainThreadId : String(selected)));
  const drafts = useRef(new Map<number, string>());
  const restored = useRef<number | null>(null);
  useEffect(() => {
    if (selected !== null && restored.current === selected) drafts.current.set(selected, text);
  }, [text, selected]);
  useEffect(() => {
    if (!switched || restored.current === selected) return;
    restored.current = selected;
    aui.composer().setText(selected === null ? "" : drafts.current.get(selected) ?? "");
  }, [switched, selected, aui]);
  return null;
}
