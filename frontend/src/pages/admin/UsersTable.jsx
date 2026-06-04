// Admin user management: filters, search, pagination, create/edit/delete, bulk actions.
import { useEffect, useState } from "react";
import { api, formatApiError } from "../../api";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../../components/ui/select";
import { Badge } from "../../components/ui/badge";
import { Dialog, DialogContent, DialogHeader, DialogTitle, DialogTrigger } from "../../components/ui/dialog";
import { Checkbox } from "../../components/ui/checkbox";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "../../components/ui/table";
import { toast } from "sonner";
import { Plus, Search, Trash2, UserCog, ShieldOff, ShieldCheck } from "lucide-react";
import { useAuth } from "../../store/auth";

const ROLES = ["student", "teacher", "hod", "admin"];
const EMPTY_CREATE = {
  name: "", userId: "", email: "", password: "", role: "student", department: "CSE",
  fatherName: "", rollNumber: "", contact: "", programme: "", semester: "",
};

export default function UsersTable() {
  const { user } = useAuth();
  const isHOD = user?.role === "hod";

  const [filters, setFilters] = useState({ role: "all", department: "all", semester: "", q: "" });
  const [page, setPage] = useState(1);
  const [data, setData] = useState({ items: [], total: 0, page_size: 20 });
  const [loading, setLoading] = useState(false);
  const [selected, setSelected] = useState(new Set());

  const [openCreate, setOpenCreate] = useState(false);
  const [createForm, setCreateForm] = useState(EMPTY_CREATE);
  const [openEdit, setOpenEdit] = useState(null);

  const load = async () => {
    setLoading(true);
    try {
      const params = { page };
      if (filters.role !== "all") params.role = filters.role;
      if (filters.department !== "all") params.department = filters.department;
      if (filters.semester) params.semester = Number(filters.semester);
      if (filters.q) params.q = filters.q;
      const { data } = await api.get("/users", { params });
      setData(data);
      setSelected(new Set());
    } catch (e) { toast.error(formatApiError(e)); }
    finally { setLoading(false); }
  };

  useEffect(() => { load(); /* eslint-disable-next-line */ }, [page, filters]);

  const submitCreate = async (e) => {
    e.preventDefault();
    try {
      const body = { ...createForm };
      if (!body.semester) delete body.semester;
      else body.semester = Number(body.semester);
      await api.post("/users", body);
      toast.success("User created");
      setOpenCreate(false);
      setCreateForm(EMPTY_CREATE);
      load();
    } catch (e) { toast.error(formatApiError(e)); }
  };

  const submitEdit = async (e) => {
    e.preventDefault();
    const u = openEdit;
    try {
      const body = {};
      ["name", "userId", "email", "role", "department", "fatherName", "rollNumber", "contact", "programme", "password"].forEach((k) => {
        if (u[`_${k}`] !== undefined && u[`_${k}`] !== "") body[k] = u[`_${k}`];
      });
      if (u._semester !== undefined && u._semester !== "") body.semester = Number(u._semester);
      if (u._reset_lock) body.reset_lock = true;
      await api.patch(`/users/${u.id}`, body);
      toast.success("User updated");
      setOpenEdit(null);
      load();
    } catch (e) { toast.error(formatApiError(e)); }
  };

  const del = async (id) => {
    if (!window.confirm("Delete this user?")) return;
    try { await api.delete(`/users/${id}`); toast.success("Deleted"); load(); }
    catch (e) { toast.error(formatApiError(e)); }
  };

  const bulk = async (path, label) => {
    if (selected.size === 0) { toast.error("Select at least one user"); return; }
    if (!window.confirm(`${label} ${selected.size} user(s)?`)) return;
    try {
      await api.post(`/users/${path}`, { ids: [...selected] });
      toast.success(`${label} done`);
      load();
    } catch (e) { toast.error(formatApiError(e)); }
  };

  return (
    <div className="space-y-6" data-testid="admin-users-page">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="text-4xl font-display font-bold">People</h1>
          <p className="text-muted-foreground mt-1">Manage users across departments and roles.</p>
        </div>
        <Dialog open={openCreate} onOpenChange={setOpenCreate}>
          <DialogTrigger asChild>
            <Button data-testid="create-user-btn"><Plus className="w-4 h-4 mr-2" /> New user</Button>
          </DialogTrigger>
          <DialogContent className="max-w-2xl">
            <DialogHeader><DialogTitle>Create user</DialogTitle></DialogHeader>
            <form onSubmit={submitCreate} className="grid md:grid-cols-2 gap-3">
              <div><Label>Name</Label><Input value={createForm.name} onChange={(e) => setCreateForm({ ...createForm, name: e.target.value })} required data-testid="create-name" /></div>
              <div><Label>User ID</Label><Input value={createForm.userId} onChange={(e) => setCreateForm({ ...createForm, userId: e.target.value })} required data-testid="create-userid" /></div>
              <div><Label>Email</Label><Input type="email" value={createForm.email} onChange={(e) => setCreateForm({ ...createForm, email: e.target.value })} required data-testid="create-email" /></div>
              <div><Label>Password</Label><Input type="text" value={createForm.password} onChange={(e) => setCreateForm({ ...createForm, password: e.target.value })} required minLength={6} data-testid="create-password" /></div>
              <div><Label>Role</Label>
                <Select value={createForm.role} onValueChange={(v) => setCreateForm({ ...createForm, role: v })}>
                  <SelectTrigger data-testid="create-role"><SelectValue /></SelectTrigger>
                  <SelectContent>{ROLES.filter(r => !isHOD || r !== "admin").map((r) => <SelectItem key={r} value={r}>{r}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div><Label>Department</Label><Input value={createForm.department} onChange={(e) => setCreateForm({ ...createForm, department: e.target.value })} required data-testid="create-dept" /></div>
              <div><Label>Father's name</Label><Input value={createForm.fatherName} onChange={(e) => setCreateForm({ ...createForm, fatherName: e.target.value })} /></div>
              <div><Label>Roll No.</Label><Input value={createForm.rollNumber} onChange={(e) => setCreateForm({ ...createForm, rollNumber: e.target.value })} /></div>
              <div><Label>Contact</Label><Input value={createForm.contact} onChange={(e) => setCreateForm({ ...createForm, contact: e.target.value })} /></div>
              <div><Label>Parent contact (SMS)</Label><Input value={createForm.parentContact} onChange={(e) => setCreateForm({ ...createForm, parentContact: e.target.value })} placeholder="e.g. 9876500001" data-testid="create-parentcontact" /></div>
              <div><Label>Programme</Label><Input value={createForm.programme} onChange={(e) => setCreateForm({ ...createForm, programme: e.target.value })} /></div>
              <div><Label>Semester</Label><Input type="number" min={1} max={10} value={createForm.semester} onChange={(e) => setCreateForm({ ...createForm, semester: e.target.value })} /></div>
              <div className="md:col-span-2"><Button type="submit" className="w-full" data-testid="create-submit">Create</Button></div>
            </form>
          </DialogContent>
        </Dialog>
      </div>

      <Card>
        <CardContent className="p-4 grid md:grid-cols-5 gap-3 items-end">
          <div>
            <Label className="text-xs">Role</Label>
            <Select value={filters.role} onValueChange={(v) => { setFilters({ ...filters, role: v }); setPage(1); }}>
              <SelectTrigger data-testid="filter-role"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="all">All roles</SelectItem>
                {ROLES.map((r) => <SelectItem key={r} value={r}>{r}</SelectItem>)}
              </SelectContent>
            </Select>
          </div>
          <div>
            <Label className="text-xs">Department</Label>
            <Input value={filters.department === "all" ? "" : filters.department} placeholder="e.g. CSE"
              onChange={(e) => { setFilters({ ...filters, department: e.target.value || "all" }); setPage(1); }} data-testid="filter-dept" />
          </div>
          <div>
            <Label className="text-xs">Semester</Label>
            <Input type="number" value={filters.semester} onChange={(e) => { setFilters({ ...filters, semester: e.target.value }); setPage(1); }} data-testid="filter-sem" />
          </div>
          <div className="md:col-span-2">
            <Label className="text-xs">Search</Label>
            <div className="relative">
              <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 w-4 h-4 text-muted-foreground" />
              <Input className="pl-9" placeholder="Name, roll no, email, userId"
                value={filters.q} onChange={(e) => { setFilters({ ...filters, q: e.target.value }); setPage(1); }}
                data-testid="filter-q" />
            </div>
          </div>
        </CardContent>
      </Card>

      {/* Bulk actions */}
      {selected.size > 0 && (
        <div className="flex items-center gap-2 p-3 rounded-lg bg-accent/20 border border-accent/40 text-sm">
          <span className="font-semibold">{selected.size} selected</span>
          <div className="flex-1" />
          <Button size="sm" variant="outline" onClick={() => bulk("bulk-activate", "Activate")} data-testid="bulk-activate"><ShieldCheck className="w-3 h-3 mr-1" /> Activate</Button>
          <Button size="sm" variant="outline" onClick={() => bulk("bulk-deactivate", "Deactivate")} data-testid="bulk-deactivate"><ShieldOff className="w-3 h-3 mr-1" /> Deactivate</Button>
          <Button size="sm" variant="destructive" onClick={() => bulk("bulk-delete", "Delete")} data-testid="bulk-delete"><Trash2 className="w-3 h-3 mr-1" /> Delete</Button>
        </div>
      )}

      <Card>
        <CardContent className="p-0">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-10">
                  <Checkbox
                    checked={selected.size > 0 && selected.size === data.items.length}
                    onCheckedChange={(v) => {
                      if (v) setSelected(new Set(data.items.map((i) => i.id)));
                      else setSelected(new Set());
                    }}
                    data-testid="select-all"
                  />
                </TableHead>
                <TableHead>Name</TableHead>
                <TableHead>User ID</TableHead>
                <TableHead>Role</TableHead>
                <TableHead>Dept</TableHead>
                <TableHead>Status</TableHead>
                <TableHead className="text-right">Actions</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {loading && (
                <TableRow><TableCell colSpan={7} className="text-center py-8 text-muted-foreground">Loading…</TableCell></TableRow>
              )}
              {!loading && data.items.length === 0 && (
                <TableRow><TableCell colSpan={7} className="text-center py-8 text-muted-foreground">No users found.</TableCell></TableRow>
              )}
              {data.items.map((u) => (
                <TableRow key={u.id} data-testid={`user-row-${u.userId}`}>
                  <TableCell>
                    <Checkbox
                      checked={selected.has(u.id)}
                      onCheckedChange={(v) => {
                        const s = new Set(selected);
                        if (v) s.add(u.id); else s.delete(u.id);
                        setSelected(s);
                      }}
                      data-testid={`select-${u.userId}`}
                    />
                  </TableCell>
                  <TableCell>
                    <div className="font-medium">{u.name}</div>
                    <div className="text-xs text-muted-foreground">{u.email}</div>
                  </TableCell>
                  <TableCell className="num">{u.userId}</TableCell>
                  <TableCell><Badge variant="outline" className="capitalize">{u.role}</Badge></TableCell>
                  <TableCell>{u.department}</TableCell>
                  <TableCell>
                    {u.active ? <Badge className="bg-teal-500/20 text-teal-600 dark:text-teal-400 border-teal-500/40">Active</Badge>
                              : <Badge variant="destructive">Locked</Badge>}
                  </TableCell>
                  <TableCell className="text-right">
                    <Button size="icon" variant="ghost" onClick={() => setOpenEdit({ ...u })} data-testid={`edit-${u.userId}`}>
                      <UserCog className="w-4 h-4" />
                    </Button>
                    <Button size="icon" variant="ghost" onClick={() => del(u.id)} data-testid={`delete-${u.userId}`}>
                      <Trash2 className="w-4 h-4 text-destructive" />
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <div className="flex items-center justify-between text-sm">
        <div className="text-muted-foreground">Total: <span className="num">{data.total}</span></div>
        <div className="flex gap-2">
          <Button size="sm" variant="outline" disabled={page === 1} onClick={() => setPage(page - 1)} data-testid="page-prev">Previous</Button>
          <div className="px-3 py-1.5 text-sm num">Page {page}</div>
          <Button size="sm" variant="outline" disabled={page * data.page_size >= data.total} onClick={() => setPage(page + 1)} data-testid="page-next">Next</Button>
        </div>
      </div>

      {/* Edit dialog */}
      <Dialog open={!!openEdit} onOpenChange={(v) => !v && setOpenEdit(null)}>
        <DialogContent className="max-w-xl">
          <DialogHeader><DialogTitle>Edit user — {openEdit?.name}</DialogTitle></DialogHeader>
          {openEdit && (
            <form onSubmit={submitEdit} className="grid md:grid-cols-2 gap-3">
              <div><Label>Name</Label><Input defaultValue={openEdit.name} onChange={(e) => openEdit._name = e.target.value} /></div>
              <div><Label>User ID</Label><Input defaultValue={openEdit.userId} onChange={(e) => openEdit._userId = e.target.value} /></div>
              <div><Label>Email</Label><Input defaultValue={openEdit.email} onChange={(e) => openEdit._email = e.target.value} /></div>
              <div><Label>Department</Label><Input defaultValue={openEdit.department} onChange={(e) => openEdit._department = e.target.value} /></div>
              <div><Label>Role</Label>
                <Select defaultValue={openEdit.role} onValueChange={(v) => openEdit._role = v}>
                  <SelectTrigger><SelectValue /></SelectTrigger>
                  <SelectContent>{ROLES.map((r) => <SelectItem key={r} value={r}>{r}</SelectItem>)}</SelectContent>
                </Select>
              </div>
              <div><Label>New password (blank = unchanged)</Label><Input type="text" onChange={(e) => openEdit._password = e.target.value} data-testid="edit-password" /></div>
              <div className="md:col-span-2 flex items-center gap-3 p-3 rounded-lg border border-accent/30 bg-accent/10">
                <Checkbox onCheckedChange={(v) => openEdit._reset_lock = !!v} data-testid="edit-unlock" />
                <span className="text-sm">Remove temporary deactivation / reset lockout</span>
              </div>
              <div className="md:col-span-2"><Button type="submit" className="w-full" data-testid="edit-submit">Save changes</Button></div>
            </form>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
