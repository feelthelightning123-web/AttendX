// Audit log viewer for admin / HOD.
// Shows subject + timetable + enrollment mutations with actor, diff and timestamps.
import { useEffect, useState } from "react";
import { api, formatApiError } from "../api";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { Badge } from "../components/ui/badge";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../components/ui/select";
import { Skeleton } from "../components/ui/skeleton";
import { toast } from "sonner";
import { History, User as UserIcon } from "lucide-react";

const ACTION_COLOR = {
  create: "bg-teal-500/20 text-teal-600 dark:text-teal-400 border-teal-500/40",
  update: "bg-amber-500/20 text-amber-600 dark:text-amber-400 border-amber-500/40",
  delete: "bg-red-500/20 text-red-500 border-red-500/40",
};

export default function AuditLog() {
  const [logs, setLogs] = useState([]);
  const [resource, setResource] = useState("all");
  const [loading, setLoading] = useState(true);

  const load = async () => {
    setLoading(true);
    try {
      const params = resource === "all" ? {} : { resource_type: resource };
      const { data } = await api.get("/audit", { params });
      setLogs(data);
    } catch (e) { toast.error(formatApiError(e)); }
    finally { setLoading(false); }
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [resource]);

  return (
    <div className="space-y-6" data-testid="audit-page">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-4xl font-display font-bold">Audit log</h1>
          <p className="text-muted-foreground mt-1">Subject & timetable mutations across the department.</p>
        </div>
        <Select value={resource} onValueChange={setResource}>
          <SelectTrigger className="w-56" data-testid="audit-filter"><SelectValue /></SelectTrigger>
          <SelectContent>
            <SelectItem value="all">All resources</SelectItem>
            <SelectItem value="subject">Subjects</SelectItem>
            <SelectItem value="timetable">Timetable slots</SelectItem>
          </SelectContent>
        </Select>
      </div>

      <Card>
        <CardHeader><CardTitle className="flex items-center gap-2 text-base"><History className="w-4 h-4 text-accent" /> Latest {logs.length} entries</CardTitle></CardHeader>
        <CardContent>
          {loading && <Skeleton className="h-32 w-full" />}
          {!loading && logs.length === 0 && (
            <div className="text-sm text-muted-foreground text-center py-6">No audit entries yet.</div>
          )}
          <div className="space-y-2">
            {logs.map((l) => (
              <div key={l.id} className="p-3 rounded-lg border border-border text-sm" data-testid={`audit-row-${l.id}`}>
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <div className="flex items-center gap-2">
                    <Badge className={`${ACTION_COLOR[l.action] || ""} capitalize`}>{l.action}</Badge>
                    <Badge variant="outline" className="capitalize">{l.resource_type}</Badge>
                    <span className="font-mono text-xs text-muted-foreground truncate max-w-xs">{l.resource_id}</span>
                  </div>
                  <span className="text-xs text-muted-foreground">{new Date(l.created_at).toLocaleString()}</span>
                </div>
                <div className="mt-2 text-xs text-muted-foreground flex items-center gap-2 flex-wrap">
                  <UserIcon className="w-3 h-3" />
                  <span>{l.actor_name} · <span className="capitalize">{l.actor_role}</span></span>
                  {l.department && <span>· {l.department}</span>}
                </div>
                {l.diff && Object.keys(l.diff).length > 0 && (
                  <pre className="mt-2 text-[11px] p-2 rounded bg-muted/50 overflow-auto">
{JSON.stringify(l.diff, null, 2)}
                  </pre>
                )}
              </div>
            ))}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}
