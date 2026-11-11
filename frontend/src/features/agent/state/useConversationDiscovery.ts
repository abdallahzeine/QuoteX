import { useState, useEffect } from "react";
import { useNavigate } from "react-router-dom";
import { agentApi, type Conversation } from "../api";
import { parseApiError } from "../../../shared/apiError";
export function useConversationDiscovery(selected: number | null, reload: number, setLoading: (loading: boolean) => void, setError: (error: string) => void) {
  const navigate = useNavigate();
  const [conversations, setConversations] = useState<Conversation[]>([]),
    [search, setSearch] = useState(""),
    [archived, setArchived] = useState(false),
    [page, setPage] = useState(1),
    [more, setMore] = useState(false);
  useEffect(() => {
    let stale = false;
    agentApi.listConversations({
      search,
      archived,
      page
    }).then(p => {
      if (stale) return;
      setConversations(p.results);
      setMore(p.has_next);
      if (!selected && p.results.length) navigate(`/agent/c/${p.results[0].id}/`, {
        replace: true
      });
      if (!selected && !p.results.length) setLoading(false);
    }).catch(e => {
      if (!stale) {
        setLoading(false);
        setError(parseApiError(e).message);
      }
    });
    return () => {
      stale = true;
    };
  }, [search, archived, page, selected, navigate, reload, setError, setLoading]);
  return {
    conversations,
    setConversations,
    search,
    setSearch,
    archived,
    setArchived,
    page,
    setPage,
    more
  };
}
