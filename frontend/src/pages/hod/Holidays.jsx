// Holidays management.
import { useEffect, useState } from "react";
import { api, formatApiError } from "../../api";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Badge } from "../../components/ui/badge";
import { toast } from "sonner";
import { CalendarX, Plus, Trash2 } from "lucide-react";
import { useAuth } from "../../store/auth";

export default function Holidays() {
  const { user } = useAuth();
  const canEdit = ["admin", "hod"].includes(user?.role);
  const [form, setForm] = useState({ date: "", description: "" });
  const [items, setItems] = useState([]);

  const load = async () => {
    try { const { data } = await api.get("/holidays"); setItems(data); } catch {}
  };
  useEffect(() => { load(); }, []);

  const add = async (e) => {
    e.preventDefault();
    try {
      await api.post("/holidays", form);
      toast.success("Holiday added");
      setForm({ date: "", description: "" });
      load();
    } catch (e) { toast.error(formatApiError(e)); }
  };

  const del = async (id) => {
    try { await api.delete(`/holidays/${id}`); load(); } catch {}
  };

  return (
    <div className="space-y-6" data-testid="holidays-page">
      <h1 className="text-4xl font-display font-bold">Holidays</h1>

      {canEdit && (
        <Card>
          <CardHeader><CardTitle>Add holiday</CardTitle></CardHeader>
          <CardContent>
            <form onSubmit={add} className="grid md:grid-cols-3 gap-3 items-end">
              <div>
                <Label>Date</Label>
                <Input type="date" value={form.date} onChange={(e) => setForm({ ...form, date: e.target.value })} required data-testid="holiday-date" />
              </div>
              <div className="md:col-span-2">
                <Label>Description</Label>
                <Input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} required data-testid="holiday-desc" />
              </div>
              <div className="md:col-span-3">
                <Button type="submit" data-testid="holiday-add"><Plus className="w-4 h-4 mr-1" /> Add</Button>
              </div>
            </form>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader><CardTitle>Upcoming & past</CardTitle></CardHeader>
        <CardContent>
          {items.length === 0 ? (
            <div className="text-sm text-muted-foreground py-6 text-center">No holidays set.</div>
          ) : (
            <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-3">
              {items.map((h) => (
                <div key={h.id} className="flex items-center justify-between p-3 border border-border rounded-lg" data-testid={`holiday-row-${h.date}`}>
                  <div className="flex items-center gap-3">
                    <div className="w-10 h-10 rounded-lg bg-accent/20 text-accent grid place-items-center">
                      <CalendarX className="w-4 h-4" />
                    </div>
                    <div>
                      <div className="num font-semibold">{h.date}</div>
                      <div className="text-xs text-muted-foreground">{h.description}</div>
                    </div>
                  </div>
                  {canEdit && (
                    <Button size="icon" variant="ghost" onClick={() => del(h.id)} data-testid={`holiday-del-${h.date}`}>
                      <Trash2 className="w-4 h-4 text-destructive" />
                    </Button>
                  )}
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
