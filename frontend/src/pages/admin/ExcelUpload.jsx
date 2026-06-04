// Admin: bulk Excel upload for students.
import { useState } from "react";
import { api, formatApiError } from "../../api";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Badge } from "../../components/ui/badge";
import { toast } from "sonner";
import { Upload, FileSpreadsheet, CheckCircle2, AlertTriangle } from "lucide-react";

export default function ExcelUpload() {
  const [file, setFile] = useState(null);
  const [dept, setDept] = useState("CSE");
  const [preview, setPreview] = useState(null);
  const [loading, setLoading] = useState(false);

  const onFile = (f) => {
    if (!f) return;
    if (!f.name.endsWith(".xlsx") && !f.name.endsWith(".xls")) {
      toast.error("Please upload an .xlsx file");
      return;
    }
    setFile(f);
    setPreview(null);
  };

  const doPreview = async () => {
    if (!file) return;
    setLoading(true);
    const fd = new FormData();
    fd.append("file", file);
    try {
      const { data } = await api.post("/users/excel-preview", fd, { headers: { "Content-Type": "multipart/form-data" } });
      setPreview(data);
    } catch (e) { toast.error(formatApiError(e)); }
    finally { setLoading(false); }
  };

  const commit = async () => {
    if (!file) return;
    setLoading(true);
    const fd = new FormData();
    fd.append("file", file);
    try {
      const { data } = await api.post(`/users/excel-commit?department=${encodeURIComponent(dept)}`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success(`Inserted ${data.inserted} · skipped duplicates: ${data.skipped_duplicates}`);
      setFile(null); setPreview(null);
    } catch (e) { toast.error(formatApiError(e)); }
    finally { setLoading(false); }
  };

  return (
    <div className="space-y-6" data-testid="excel-upload-page">
      <div>
        <h1 className="text-4xl font-display font-bold">Bulk upload</h1>
        <p className="text-muted-foreground mt-1">Import students from an Excel (.xlsx) file.</p>
      </div>

      <Card>
        <CardHeader><CardTitle>Step 1 — Upload file</CardTitle></CardHeader>
        <CardContent>
          <div className="grid md:grid-cols-3 gap-4 items-end">
            <div className="md:col-span-2">
              <Label>File (required columns: name, fatherName, userId, rollNumber, contact, email, programme, semester, password)</Label>
              <label
                onDragOver={(e) => e.preventDefault()}
                onDrop={(e) => { e.preventDefault(); onFile(e.dataTransfer.files?.[0]); }}
                className="flex flex-col items-center gap-2 p-8 border-2 border-dashed border-border rounded-lg cursor-pointer hover:bg-secondary/60 transition-colors"
              >
                <Upload className="w-8 h-8 text-muted-foreground" />
                <span className="text-sm font-semibold">{file ? file.name : "Click or drag & drop .xlsx"}</span>
                {file && <span className="text-xs text-muted-foreground">{(file.size / 1024).toFixed(1)} KB</span>}
                <input type="file" accept=".xlsx,.xls" className="hidden" onChange={(e) => onFile(e.target.files?.[0])} data-testid="excel-file-input" />
              </label>
            </div>
            <div>
              <Label>Default department</Label>
              <Input value={dept} onChange={(e) => setDept(e.target.value)} data-testid="excel-dept" />
            </div>
          </div>
          <Button onClick={doPreview} disabled={!file || loading} className="mt-4" data-testid="excel-preview-btn">
            <FileSpreadsheet className="w-4 h-4 mr-2" /> {loading ? "Parsing…" : "Preview file"}
          </Button>
        </CardContent>
      </Card>

      {preview && (
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center justify-between">
              <span>Step 2 — Review</span>
              <div className="flex gap-2 text-sm">
                <Badge variant="outline" className="num">{preview.total} rows</Badge>
                {preview.errors.length > 0
                  ? <Badge variant="destructive" className="num">{preview.errors.length} errors</Badge>
                  : <Badge className="bg-teal-500/20 text-teal-600 dark:text-teal-400 border-teal-500/40">Clean</Badge>}
              </div>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <div className="max-h-[400px] overflow-auto border border-border rounded-lg">
              <table className="w-full text-sm">
                <thead className="sticky top-0 bg-card">
                  <tr className="text-left text-muted-foreground text-xs uppercase">
                    <th className="p-2">Row</th>
                    <th className="p-2">Name</th>
                    <th className="p-2">User ID</th>
                    <th className="p-2">Email</th>
                    <th className="p-2">Roll</th>
                    <th className="p-2">Errors</th>
                  </tr>
                </thead>
                <tbody>
                  {preview.rows.map((r) => (
                    <tr key={r.row} className="border-t border-border">
                      <td className="p-2 num">{r.row}</td>
                      <td className="p-2">{r.data.name}</td>
                      <td className="p-2 num">{r.data.userId}</td>
                      <td className="p-2">{r.data.email}</td>
                      <td className="p-2 num">{r.data.rollNumber}</td>
                      <td className="p-2">
                        {r.errors.length === 0
                          ? <span className="text-teal-600 dark:text-teal-400 inline-flex items-center gap-1"><CheckCircle2 className="w-3 h-3" /> OK</span>
                          : <span className="text-destructive inline-flex items-center gap-1"><AlertTriangle className="w-3 h-3" /> {r.errors.join(", ")}</span>
                        }
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Button onClick={commit} disabled={loading || preview.errors.length > 0} className="mt-4" data-testid="excel-commit-btn">
              Step 3 — Import {preview.total} students
            </Button>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
