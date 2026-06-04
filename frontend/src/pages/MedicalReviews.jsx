// Medical review queue for teacher/HOD/admin.
import { useEffect, useState } from "react";
import { api, formatApiError } from "../api";
import { Card, CardContent, CardHeader, CardTitle } from "../components/ui/card";
import { Button } from "../components/ui/button";
import { Badge } from "../components/ui/badge";
import { Input } from "../components/ui/input";
import { toast } from "sonner";
import { CheckCircle2, XCircle, AlertTriangle } from "lucide-react";

export default function MedicalReviews() {
  const [items, setItems] = useState([]);
  const [notes, setNotes] = useState({});

  const load = async () => {
    try { const { data } = await api.get("/medical"); setItems(data); } catch {}
  };
  useEffect(() => { load(); }, []);

  const decide = async (id, decision) => {
    try {
      await api.post(`/medical/${id}/decision`, { decision, note: notes[id] || null });
      toast.success(`Request ${decision}d`);
      load();
    } catch (e) { toast.error(formatApiError(e)); }
  };

  return (
    <div className="space-y-6" data-testid="medical-reviews-page">
      <h1 className="text-4xl font-display font-bold">Medical reviews</h1>

      <Card>
        <CardHeader><CardTitle>Pending and decided</CardTitle></CardHeader>
        <CardContent className="space-y-3">
          {items.length === 0 && <div className="text-sm text-muted-foreground text-center py-6">No requests yet.</div>}
          {items.map((r) => (
            <div key={r.id} className="p-4 rounded-lg border border-border" data-testid={`review-row-${r.id}`}>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="font-semibold">{r.student_name} <span className="text-xs text-muted-foreground">· {r.department}</span></div>
                  <div className="text-sm mt-1">
                    <span className="num">{r.from_date} → {r.to_date}</span>
                    <span className="text-muted-foreground"> · {r.days} days</span>
                  </div>
                  <div className="text-sm mt-2">{r.reason}</div>
                  {r.warning && <div className="flex items-center gap-2 text-xs text-accent mt-2"><AlertTriangle className="w-3 h-3" /> {r.warning}</div>}
                  {r.certificate_base64 && (
                    <a href={r.certificate_base64} target="_blank" rel="noreferrer" className="text-xs text-accent underline mt-2 inline-block">
                      View certificate
                    </a>
                  )}
                </div>
                <Badge variant={r.status === "approved" ? "default" : r.status === "rejected" ? "destructive" : "secondary"}>{r.status}</Badge>
              </div>

              {r.status === "pending" && (
                <div className="mt-3 flex items-center gap-2">
                  <Input
                    placeholder="Reviewer note (optional)"
                    value={notes[r.id] || ""}
                    onChange={(e) => setNotes({ ...notes, [r.id]: e.target.value })}
                    className="flex-1"
                    data-testid={`note-${r.id}`}
                  />
                  <Button size="sm" onClick={() => decide(r.id, "approve")} data-testid={`approve-${r.id}`}>
                    <CheckCircle2 className="w-3 h-3 mr-1" /> Approve
                  </Button>
                  <Button size="sm" variant="destructive" onClick={() => decide(r.id, "reject")} data-testid={`reject-${r.id}`}>
                    <XCircle className="w-3 h-3 mr-1" /> Reject
                  </Button>
                </div>
              )}
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}
