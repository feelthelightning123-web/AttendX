// First-login security question setup (mandatory).
import { useState } from "react";
import { useAuth } from "../../store/auth";
import { useNavigate } from "react-router-dom";
import { api, formatApiError } from "../../api";
import { Button } from "../../components/ui/button";
import { Input } from "../../components/ui/input";
import { Label } from "../../components/ui/label";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "../../components/ui/select";
import { Card, CardContent, CardHeader, CardTitle } from "../../components/ui/card";
import { toast } from "sonner";
import { ShieldCheck } from "lucide-react";

const QUESTIONS = [
  "What is your mother's maiden name?",
  "What city were you born in?",
  "What was the name of your first school?",
  "What is your pet's name?",
  "What is your favourite book?",
  "What is the name of your best childhood friend?",
];

export default function FirstLoginSecurity() {
  const { user, refresh } = useAuth();
  const nav = useNavigate();
  const [question, setQuestion] = useState(QUESTIONS[0]);
  const [answer, setAnswer] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [loading, setLoading] = useState(false);

  const submit = async (e) => {
    e.preventDefault();
    setLoading(true);
    try {
      await api.post("/auth/first-login/set-security", {
        question,
        answer: answer.trim().toLowerCase(),
        new_password: newPassword || null,
      });
      toast.success("Security details saved. Welcome to Attenzo!");
      const fresh = await refresh();
      const r = fresh?.role;
      if (r === "admin") nav("/admin");
      else if (r === "hod") nav("/hod");
      else if (r === "teacher") nav("/teacher");
      else nav("/student");
    } catch (e) {
      toast.error(formatApiError(e));
    } finally {
      setLoading(false);
    }
  };

  if (!user) return null;

  return (
    <div className="min-h-screen flex items-center justify-center p-6">
      <Card className="w-full max-w-lg">
        <CardHeader>
          <div className="flex items-center gap-2 text-accent">
            <ShieldCheck className="w-5 h-5" />
            <div className="text-xs uppercase tracking-widest">One-time setup</div>
          </div>
          <CardTitle className="font-display text-3xl">Secure your account</CardTitle>
          <p className="text-sm text-muted-foreground">
            Pick a security question and an answer only you know. You will use this to recover your account if you
            forget your password.
          </p>
        </CardHeader>
        <CardContent>
          <form onSubmit={submit} className="space-y-4">
            <div>
              <Label>Security question</Label>
              <Select value={question} onValueChange={setQuestion}>
                <SelectTrigger data-testid="first-login-question"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {QUESTIONS.map((q) => <SelectItem key={q} value={q}>{q}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label htmlFor="ans">Answer</Label>
              <Input
                id="ans"
                value={answer}
                onChange={(e) => setAnswer(e.target.value)}
                placeholder="Answer (case-insensitive)"
                data-testid="first-login-answer"
                required
              />
            </div>
            <div>
              <Label htmlFor="np">Change password (optional)</Label>
              <Input
                id="np"
                type="password"
                value={newPassword}
                onChange={(e) => setNewPassword(e.target.value)}
                placeholder="Leave blank to keep current password"
                data-testid="first-login-password"
              />
            </div>
            <Button type="submit" disabled={loading || answer.length < 2} className="w-full" data-testid="first-login-submit">
              {loading ? "Saving…" : "Save & continue"}
            </Button>
          </form>
        </CardContent>
      </Card>
    </div>
  );
}
