// Shared announcements page (HOD, Admin create; everyone reads).
import { useEffect, useState } from "react";
import { api, formatApiError } from "../../api";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Textarea } from "../../components/ui/textarea";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../../components/ui/select";
import { Badge } from "../../components/ui/badge";
import { toast } from "sonner";
import { Megaphone, Trash2 } from "lucide-react";
import { useAuth } from "../../store/auth";

export default function Announcements() {
  const { user } = useAuth();
  const canPost = ["admin", "hod", "teacher"].includes(user?.role);
  const [alerts, setAlerts] = useState([]);
  const [form, setForm] = useState({ title: "", message: "", scope: "global", target: "", severity: "info" });

  const load = async () => {
    try { const { data } = await api.get("/alerts"); setAlerts(data); } catch {}
  };
  useEffect(() => { load(); }, []);

  const post = async (e) => {
    e.preventDefault();
    try {
      const body = { ...form };
      if (body.scope === "global") delete body.target;
      await api.post("/alerts", body);
      toast.success("Announcement posted");
      setForm({ title: "", message: "", scope: "global", target: "", severity: "info" });
      load();
    } catch (e) { toast.error(formatApiError(e)); }
  };

  const del = async (id) => {
    if (user.role === "student" || user.role === "teacher") return;
    try { await api.delete(`/alerts/${id}`); load(); } catch {}
  };

  return (
    <div className="space-y-6" data-testid="announcements-page">
      <h1 className="text-4xl font-display font-bold">Announcements</h1>

      {canPost && (
        <Card>
          <CardHeader><CardTitle>New announcement</CardTitle></CardHeader>
          <CardContent>
            <form onSubmit={post} className="grid md:grid-cols-2 gap-3">
              <div className="md:col-span-2">
                <Label>Title</Label>
                <Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required data-testid="announce-title" />
              </div>
              <div className="md:col-span-2">
                <Label>Message</Label>
                <Textarea rows={3} value={form.message} onChange={(e) => setForm({ ...form, message: e.target.value })} required data-testid="announce-message" />
              </div>
              <div>
                <Label>Scope</Label>
                <Select value={form.scope} onValueChange={(v) => setForm({ ...form, scope: v })}>
                  <SelectTrigger data-testid="announce-scope"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="global">Everyone</SelectItem>
                    <SelectItem value="role">By role</SelectItem>
                    <SelectItem value="department">By department</SelectItem>
                    <SelectItem value="user">Specific user ID</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              {form.scope !== "global" && (
                <div>
                  <Label>{form.scope === "role" ? "Role" : form.scope === "department" ? "Department" : "User ID"}</Label>
                  <Input value={form.target} onChange={(e) => setForm({ ...form, target: e.target.value })} required data-testid="announce-target" />
                </div>
              )}
              <div>
                <Label>Severity</Label>
                <Select value={form.severity} onValueChange={(v) => setForm({ ...form, severity: v })}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="info">Info</SelectItem>
                    <SelectItem value="warning">Warning</SelectItem>
                    <SelectItem value="critical">Critical</SelectItem>
                  </SelectContent>
                </Select>
              </div>
              <div className="md:col-span-2"><Button type="submit" data-testid="announce-submit"><Megaphone className="w-4 h-4 mr-2" /> Post</Button></div>
            </form>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader><CardTitle>All announcements</CardTitle></CardHeader>
        <CardContent>
          {alerts.length === 0 ? (
            <div className="text-sm text-muted-foreground py-6 text-center">No announcements yet.</div>
          ) : (
            <div className="space-y-3">
              {alerts.map((a) => (
                <div key={a.id} className="p-4 rounded-lg border border-border" data-testid={`alert-row-${a.id}`}>
                  <div className="flex justify-between gap-2">
                    <div>
                      <div className="font-semibold">{a.title}</div>
                      <div className="text-xs text-muted-foreground">
                        {new Date(a.created_at).toLocaleString()} · {a.scope}{a.target ? ` · ${a.target}` : ""}
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge variant={a.severity === "critical" ? "destructive" : "secondary"}>{a.severity}</Badge>
                      {(user.role === "admin" || user.role === "hod") && (
                        <Button size="icon" variant="ghost" onClick={() => del(a.id)} data-testid={`delete-alert-${a.id}`}>
                          <Trash2 className="w-4 h-4 text-destructive" />
                        </Button>
                      )}
                    </div>
                  </div>
                  <div className="text-sm mt-2">{a.message}</div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
