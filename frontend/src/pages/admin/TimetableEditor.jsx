// Drag-and-drop timetable editor for HOD / Admin using @dnd-kit.
// - Loads weekly slots for a given branch+semester (HOD is locked to own dept).
// - Drag a slot card between day columns -> PATCH /timetable/{id}/day.
// - Shows uneven durations + location.
import { useEffect, useMemo, useState } from "react";
import { api, formatApiError } from "../../api";
import { useAuth } from "../../store/auth";
import { DndContext, useDraggable, useDroppable, closestCenter, PointerSensor, useSensor, useSensors } from "@dnd-kit/core";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Badge } from "../../components/ui/badge";
import { toast } from "sonner";
import { GripVertical, MapPin, User } from "lucide-react";

const DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"];

function SlotCard({ slot }) {
  const { attributes, listeners, setNodeRef, transform, isDragging } = useDraggable({ id: slot.id });
  const style = {
    transform: transform ? `translate3d(${transform.x}px, ${transform.y}px, 0)` : undefined,
    opacity: isDragging ? 0.5 : 1,
  };
  return (
    <div
      ref={setNodeRef}
      style={style}
      {...attributes}
      {...listeners}
      data-testid={`drag-slot-${slot.id}`}
      className="p-2.5 rounded-lg border border-accent/40 bg-accent/5 cursor-grab active:cursor-grabbing text-xs hover:border-accent transition-colors"
    >
      <div className="flex items-center justify-between gap-1">
        <span className="num font-semibold">{slot.start_time}–{slot.end_time}</span>
        <GripVertical className="w-3 h-3 text-muted-foreground" />
      </div>
      <div className="mt-1">
        <Badge variant="outline" className="num text-[9px] px-1.5">{slot.subject_code}</Badge>
      </div>
      <div className="font-semibold mt-1 leading-tight">{slot.subject_name}</div>
      <div className="mt-1.5 text-[11px] text-muted-foreground space-y-0.5">
        <div className="flex items-center gap-1"><MapPin className="w-3 h-3" /> {slot.location}</div>
        <div className="flex items-center gap-1"><User className="w-3 h-3" /> {slot.teacher_name}</div>
      </div>
    </div>
  );
}

function DayColumn({ day, slots }) {
  const { isOver, setNodeRef } = useDroppable({ id: `day-${day}` });
  return (
    <div
      ref={setNodeRef}
      data-testid={`drop-day-${day}`}
      className={`p-3 min-h-[300px] border border-dashed rounded-lg transition-colors ${
        isOver ? "border-accent bg-accent/10" : "border-border"
      }`}
    >
      <div className="text-[10px] uppercase tracking-widest text-muted-foreground mb-3 capitalize">{day}</div>
      <div className="space-y-2">
        {slots.length === 0 ? <div className="text-xs text-muted-foreground">—</div> : null}
        {slots.map((s) => <SlotCard key={s.id} slot={s} />)}
      </div>
    </div>
  );
}

export default function TimetableEditor() {
  const { user } = useAuth();
  const hodDept = user?.role === "hod" ? user.department : null;
  const [filter, setFilter] = useState({ branch: hodDept || "CSE", semester: 5 });
  const [slots, setSlots] = useState([]);
  const sensors = useSensors(useSensor(PointerSensor, { activationConstraint: { distance: 5 } }));

  const load = async () => {
    try {
      const { data } = await api.get("/timetable", { params: filter });
      setSlots(data);
    } catch (e) { toast.error(formatApiError(e)); }
  };
  useEffect(() => { load(); /* eslint-disable-next-line */ }, [filter.branch, filter.semester]);

  const byDay = useMemo(() => {
    const m = Object.fromEntries(DAYS.map((d) => [d, []]));
    slots.forEach((s) => { if (m[s.day]) m[s.day].push(s); });
    Object.values(m).forEach((arr) => arr.sort((a, b) => a.start_time.localeCompare(b.start_time)));
    return m;
  }, [slots]);

  const onDragEnd = async (e) => {
    if (!e.over) return;
    const targetDay = String(e.over.id).replace("day-", "");
    const slot = slots.find((s) => s.id === e.active.id);
    if (!slot || slot.day === targetDay) return;

    // Optimistic update
    setSlots((prev) => prev.map((s) => (s.id === slot.id ? { ...s, day: targetDay } : s)));
    try {
      await api.patch(`/timetable/${slot.id}/day`, { day: targetDay });
      toast.success(`Moved to ${targetDay}`);
    } catch (err) {
      toast.error(formatApiError(err));
      // Rollback
      setSlots((prev) => prev.map((s) => (s.id === slot.id ? { ...s, day: slot.day } : s)));
    }
  };

  return (
    <div className="space-y-6" data-testid="tt-editor-page">
      <div>
        <h1 className="text-4xl font-display font-bold">Timetable editor</h1>
        <p className="text-muted-foreground mt-1">
          Drag a class between day columns to reschedule. Teacher overlap is detected on drop.
        </p>
      </div>

      <Card>
        <CardContent className="p-4 grid md:grid-cols-3 gap-3 items-end">
          <div>
            <Label>Branch</Label>
            <Input value={filter.branch} onChange={(e) => setFilter({ ...filter, branch: e.target.value })} disabled={!!hodDept} data-testid="tte-branch" />
          </div>
          <div>
            <Label>Semester</Label>
            <Input type="number" value={filter.semester} onChange={(e) => setFilter({ ...filter, semester: Number(e.target.value) })} data-testid="tte-sem" />
          </div>
          <div className="text-xs text-muted-foreground">
            {slots.length} slots loaded.
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader><CardTitle>Weekly grid</CardTitle></CardHeader>
        <CardContent>
          <DndContext sensors={sensors} collisionDetection={closestCenter} onDragEnd={onDragEnd}>
            <div className="grid grid-cols-1 md:grid-cols-7 gap-2">
              {DAYS.map((d) => <DayColumn key={d} day={d} slots={byDay[d]} />)}
            </div>
          </DndContext>
        </CardContent>
      </Card>
    </div>
  );
}
