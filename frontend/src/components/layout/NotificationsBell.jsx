// Notifications bell - listens to Socket.io `alert:new` events + periodic refetch.
import { useEffect, useState } from "react";
import { Bell } from "lucide-react";
import { api } from "../../api";
import { useRealtime } from "../../store/realtime";
import { Popover, PopoverContent, PopoverTrigger } from "../ui/popover";
import { Button } from "../ui/button";
import { Badge } from "../ui/badge";

export default function NotificationsBell() {
  const [alerts, setAlerts] = useState([]);
  const { subscribe } = useRealtime();

  const load = async () => {
    try {
      const { data } = await api.get("/alerts");
      setAlerts(data);
    } catch { /* silent */ }
  };

  useEffect(() => {
    load();
    // Still poll every 60s as a safety net
    const id = setInterval(load, 60000);
    const unsub = subscribe(() => load());
    return () => { clearInterval(id); unsub(); };
    // eslint-disable-next-line
  }, []);

  const unread = alerts.filter((a) => !a.read).length;

  const markRead = async (id) => {
    try { await api.post(`/alerts/${id}/read`); load(); } catch { /* silent */ }
  };

  return (
    <Popover>
      <PopoverTrigger asChild>
        <Button variant="ghost" size="icon" className="relative" data-testid="notification-bell">
          <Bell className="w-4 h-4" />
          {unread > 0 && (
            <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-destructive text-destructive-foreground text-[10px] font-bold grid place-items-center">
              {unread}
            </span>
          )}
        </Button>
      </PopoverTrigger>
      <PopoverContent className="w-96 max-h-[60vh] overflow-auto" align="end">
        <div className="font-display font-semibold mb-3">Notifications</div>
        {alerts.length === 0 && (
          <div className="text-sm text-muted-foreground py-4 text-center">No notifications yet.</div>
        )}
        <div className="space-y-2">
          {alerts.map((a) => (
            <button
              key={a.id}
              onClick={() => markRead(a.id)}
              data-testid={`alert-item-${a.id}`}
              className={`w-full text-left p-3 rounded-lg border transition-colors ${
                a.read ? "border-border bg-card" : "border-accent/40 bg-accent/10"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="font-semibold text-sm">{a.title}</div>
                <Badge variant={a.severity === "critical" ? "destructive" : "secondary"} className="text-[10px]">
                  {a.severity || "info"}
                </Badge>
              </div>
              <div className="text-xs text-muted-foreground mt-1">{a.message}</div>
              <div className="text-[10px] text-muted-foreground mt-1">
                {new Date(a.created_at).toLocaleString()}
              </div>
            </button>
          ))}
        </div>
      </PopoverContent>
    </Popover>
  );
}
