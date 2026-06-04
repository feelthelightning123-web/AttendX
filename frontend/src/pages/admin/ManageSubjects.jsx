// Admin / HOD: Manage Subjects & Timetable assignments.
// Single workflow:
//   1. Create a subject (name, code, branch, semester) + pick a teacher.
//   2. Enroll students.
//   3. Add timetable slot(s) with day + start/end time + location.
import { useEffect, useMemo, useState } from "react";
import { api, formatApiError } from "../../api";
import { useAuth } from "../../store/auth";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../../components/ui/select";
import { Badge } from "../../components/ui/badge";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "../../components/ui/dialog";
import { Checkbox } from "../../components/ui/checkbox";
import { toast } from "sonner";
import { Plus, Users, Trash2, CalendarClock, BookOpen } from "lucide-react";

const DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday"];

export default function ManageSubjects() {
  const { user } = useAuth();
  const hodDept = user?.role === "hod" ? user.department : null;

  // Lists
  const [subjects, setSubjects] = useState([]);
  const [teachers, setTeachers] = useState([]);
  const [timetable, setTimetable] = useState([]);

  // Create-subject form
  const [form, setForm] = useState({
    name: "", code: "", department: hodDept || "CSE",
    semester: 5, teacher_id: "", total_planned_classes: 40,
  });

  // Enrollment dialog state
  const [enrollSubject, setEnrollSubject] = useState(null);
  const [students, setStudents] = useState([]);
  const [selected, setSelected] = useState(new Set());
  const [roster, setRoster] = useState([]);

  // Timetable-slot dialog state
  const [slotSubject, setSlotSubject] = useState(null);
  const [slotForm, setSlotForm] = useState({ day: "monday", start_time: "09:00", end_time: "10:00", location: "" });

  const loadAll = async () => {
    try {
      const [s, tt] = await Promise.all([api.get("/subjects"), api.get("/timetable")]);
      setSubjects(s.data);
      setTimetable(tt.data);
      const tRes = await api.get("/users", { params: { role: "teacher", page_size: 200, ...(hodDept ? { department: hodDept } : {}) } });
      setTeachers(tRes.data.items);
      if (!form.teacher_id && tRes.data.items[0]) setForm((f) => ({ ...f, teacher_id: tRes.data.items[0].id }));
    } catch (e) { toast.error(formatApiError(e)); }
  };

  useEffect(() => { loadAll(); /* eslint-disable-next-line */ }, []);

  const createSubject = async (e) => {
    e.preventDefault();
    try {
      await api.post("/subjects", {
        ...form,
        semester: Number(form.semester),
        total_planned_classes: Number(form.total_planned_classes),
      });
      toast.success("Subject created & assigned");
      setForm({ ...form, name: "", code: "" });
      loadAll();
    } catch (e) { toast.error(formatApiError(e)); }
  };

  const deleteSubject = async (id) => {
    if (!window.confirm("Delete this subject? All attendance records and timetable slots will also be removed.")) return;
    try { await api.delete(`/subjects/${id}`); toast.success("Deleted"); loadAll(); }
    catch (e) { toast.error(formatApiError(e)); }
  };

  // --- Enrollment dialog ---
  const openEnroll = async (s) => {
    setEnrollSubject(s);
    setSelected(new Set());
    try {
      const all = await api.get("/users", { params: { role: "student", department: s.department, semester: s.semester, page_size: 200 } });
      setStudents(all.data.items);
      const rs = await api.get(`/subjects/${s.id}/students`);
      setRoster(rs.data);
    } catch (e) { toast.error(formatApiError(e)); }
  };

  const addStudents = async () => {
    if (selected.size === 0) return toast.error("Select at least one student");
    try {
      await api.post(`/subjects/${enrollSubject.id}/add-students`, { student_ids: [...selected] });
      toast.success(`Added ${selected.size}`);
      openEnroll(enrollSubject);
      loadAll();
    } catch (e) { toast.error(formatApiError(e)); }
  };

  const removeStudent = async (sid) => {
    try {
      await api.post(`/subjects/${enrollSubject.id}/remove-students`, { student_ids: [sid] });
      openEnroll(enrollSubject);
      loadAll();
    } catch (e) { toast.error(formatApiError(e)); }
  };

  // --- Timetable slot dialog ---
  const openSlot = (s) => {
    setSlotSubject(s);
    setSlotForm({ day: "monday", start_time: "09:00", end_time: "10:00", location: "" });
  };

  const addSlot = async (e) => {
    e.preventDefault();
    try {
      await api.post("/timetable", {
        ...slotForm,
        subject_id: slotSubject.id,
        teacher_id: slotSubject.teacher_id,
        branch: slotSubject.department,
        semester: slotSubject.semester,
      });
      toast.success("Slot added");
      const tt = await api.get("/timetable");
      setTimetable(tt.data);
    } catch (e) { toast.error(formatApiError(e)); }
  };

  const delSlot = async (slotId) => {
    try {
      await api.delete(`/timetable/${slotId}`);
      const tt = await api.get("/timetable");
      setTimetable(tt.data);
    } catch (e) { toast.error(formatApiError(e)); }
  };

  const slotsBySubject = useMemo(() => {
    const m = {};
    timetable.forEach((s) => { (m[s.subject_id] = m[s.subject_id] || []).push(s); });
    return m;
  }, [timetable]);

  return (
    <div className="space-y-8" data-testid="manage-subjects-page">
      <div>
        <h1 className="text-4xl font-display font-bold">Subjects & Timetable</h1>
        <p className="text-muted-foreground mt-1">
          Create subjects, assign them to teachers and pin them to weekly time slots.
          {hodDept && <> Scoped to <b>{hodDept}</b> department.</>}
        </p>
      </div>

      <Card>
        <CardHeader><CardTitle>Create & assign subject</CardTitle></CardHeader>
        <CardContent>
          <form onSubmit={createSubject} className="grid md:grid-cols-6 gap-3">
            <div className="md:col-span-2">
              <Label>Name</Label>
              <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required data-testid="ms-name" />
            </div>
            <div>
              <Label>Code</Label>
              <Input value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required data-testid="ms-code" />
            </div>
            <div>
              <Label>Branch</Label>
              <Input value={form.department} onChange={(e) => setForm({ ...form, department: e.target.value })} disabled={!!hodDept} required data-testid="ms-branch" />
            </div>
            <div>
              <Label>Semester</Label>
              <Input type="number" min={1} max={10} value={form.semester} onChange={(e) => setForm({ ...form, semester: e.target.value })} required data-testid="ms-sem" />
            </div>
            <div>
              <Label>Planned classes</Label>
              <Input type="number" min={5} max={200} value={form.total_planned_classes} onChange={(e) => setForm({ ...form, total_planned_classes: e.target.value })} data-testid="ms-total" />
            </div>

            <div className="md:col-span-6">
              <Label>Assign teacher</Label>
              <Select value={form.teacher_id} onValueChange={(v) => setForm({ ...form, teacher_id: v })}>
                <SelectTrigger data-testid="ms-teacher"><SelectValue placeholder="Pick a teacher" /></SelectTrigger>
                <SelectContent>
                  {teachers.map((t) => <SelectItem key={t.id} value={t.id}>{t.name} — {t.department} ({t.userId})</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div className="md:col-span-6">
              <Button type="submit" data-testid="ms-create"><Plus className="w-4 h-4 mr-1" /> Create subject</Button>
            </div>
          </form>
        </CardContent>
      </Card>

      <div>
        <h2 className="text-xl font-display font-semibold mb-4">All subjects</h2>
        <div className="grid md:grid-cols-2 lg:grid-cols-3 gap-4">
          {subjects.map((s) => (
            <Card key={s.id} data-testid={`ms-row-${s.code}`}>
              <CardContent className="p-6 space-y-3">
                <div className="flex items-center justify-between">
                  <Badge variant="outline" className="num text-[10px]">{s.code}</Badge>
                  <span className="text-xs text-muted-foreground">Sem {s.semester} · {s.department}</span>
                </div>
                <div>
                  <div className="font-display font-semibold text-lg">{s.name}</div>
                  <div className="text-xs text-muted-foreground flex items-center gap-1 mt-1">
                    <BookOpen className="w-3 h-3" /> {s.teacher_name}
                  </div>
                </div>

                {/* Timetable slots for this subject */}
                <div className="pt-3 border-t border-border">
                  <div className="text-[10px] uppercase tracking-widest text-muted-foreground mb-2">Weekly slots</div>
                  {(slotsBySubject[s.id] || []).length === 0 && (
                    <div className="text-xs text-muted-foreground">No slots yet.</div>
                  )}
                  <div className="space-y-1">
                    {(slotsBySubject[s.id] || []).map((sl) => (
                      <div key={sl.id} className="flex items-center justify-between text-xs p-1.5 rounded border border-border">
                        <span className="capitalize font-medium">{sl.day}</span>
                        <span className="num text-muted-foreground">{sl.start_time}–{sl.end_time}</span>
                        <span className="text-muted-foreground truncate">{sl.location}</span>
                        <button onClick={() => delSlot(sl.id)} className="text-destructive hover:underline" data-testid={`del-slot-${sl.id}`}>
                          <Trash2 className="w-3 h-3" />
                        </button>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="flex gap-2 pt-2">
                  <Button variant="outline" size="sm" className="flex-1" onClick={() => openEnroll(s)} data-testid={`ms-enroll-${s.code}`}>
                    <Users className="w-3.5 h-3.5 mr-1" /> Students
                  </Button>
                  <Button variant="outline" size="sm" className="flex-1" onClick={() => openSlot(s)} data-testid={`ms-slot-${s.code}`}>
                    <CalendarClock className="w-3.5 h-3.5 mr-1" /> Slot
                  </Button>
                  <Button variant="ghost" size="icon" onClick={() => deleteSubject(s.id)} data-testid={`ms-del-${s.code}`}>
                    <Trash2 className="w-4 h-4 text-destructive" />
                  </Button>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      </div>

      {/* Enrollment dialog */}
      <Dialog open={!!enrollSubject} onOpenChange={(v) => !v && setEnrollSubject(null)}>
        <DialogContent className="max-w-3xl">
          <DialogHeader><DialogTitle>Students — {enrollSubject?.name}</DialogTitle></DialogHeader>
          {enrollSubject && (
            <div className="grid md:grid-cols-2 gap-4">
              <div>
                <div className="text-xs uppercase text-muted-foreground mb-2">Enrolled ({roster.length})</div>
                <div className="space-y-2 max-h-80 overflow-auto pr-2">
                  {roster.map((st) => (
                    <div key={st.id} className="flex items-center justify-between p-2 rounded border border-border text-sm">
                      <div>
                        <div className="font-medium">{st.name}</div>
                        <div className="text-xs text-muted-foreground num">{st.rollNumber || st.userId}</div>
                      </div>
                      <Button size="icon" variant="ghost" onClick={() => removeStudent(st.id)} data-testid={`unenroll-${st.id}`}>
                        <Trash2 className="w-4 h-4 text-destructive" />
                      </Button>
                    </div>
                  ))}
                  {roster.length === 0 && <div className="text-xs text-muted-foreground">None yet.</div>}
                </div>
              </div>
              <div>
                <div className="text-xs uppercase text-muted-foreground mb-2">
                  Available ({enrollSubject.department}, sem {enrollSubject.semester})
                </div>
                <div className="space-y-2 max-h-72 overflow-auto pr-2">
                  {students.filter((st) => !(enrollSubject.students || []).includes(st.id)).map((st) => (
                    <label key={st.id} className="flex items-center gap-3 p-2 rounded border border-border text-sm">
                      <Checkbox
                        checked={selected.has(st.id)}
                        onCheckedChange={(v) => { const s = new Set(selected); if (v) s.add(st.id); else s.delete(st.id); setSelected(s); }}
                        data-testid={`enroll-${st.id}`}
                      />
                      <div>
                        <div className="font-medium">{st.name}</div>
                        <div className="text-xs text-muted-foreground num">{st.rollNumber || st.userId}</div>
                      </div>
                    </label>
                  ))}
                </div>
                <Button onClick={addStudents} className="mt-3 w-full" data-testid="enroll-submit">
                  Add selected ({selected.size})
                </Button>
              </div>
            </div>
          )}
        </DialogContent>
      </Dialog>

      {/* Timetable slot dialog */}
      <Dialog open={!!slotSubject} onOpenChange={(v) => !v && setSlotSubject(null)}>
        <DialogContent>
          <DialogHeader><DialogTitle>New weekly slot — {slotSubject?.name}</DialogTitle></DialogHeader>
          {slotSubject && (
            <form onSubmit={addSlot} className="grid grid-cols-2 gap-3">
              <div className="col-span-2 text-sm text-muted-foreground">
                Teacher: <b>{slotSubject.teacher_name}</b> · {slotSubject.department} · Sem {slotSubject.semester}
              </div>
              <div className="col-span-2">
                <Label>Day</Label>
                <Select value={slotForm.day} onValueChange={(v) => setSlotForm({ ...slotForm, day: v })}>
                  <SelectTrigger data-testid="slot-day"><SelectValue /></SelectTrigger>
                  <SelectContent>{DAYS.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div><Label>Start</Label><Input type="time" value={slotForm.start_time} onChange={(e) => setSlotForm({ ...slotForm, start_time: e.target.value })} required data-testid="slot-start" /></div>
              <div><Label>End</Label><Input type="time" value={slotForm.end_time} onChange={(e) => setSlotForm({ ...slotForm, end_time: e.target.value })} required data-testid="slot-end" /></div>
              <div className="col-span-2">
                <Label>Location (classroom / lab)</Label>
                <Input value={slotForm.location} onChange={(e) => setSlotForm({ ...slotForm, location: e.target.value })} placeholder="e.g. Lab-204" required data-testid="slot-loc" />
              </div>
              <div className="col-span-2"><Button type="submit" className="w-full" data-testid="slot-save">Add slot</Button></div>
            </form>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
