import { useState } from "react";
import { useRouter } from "next/router";
import { authFetch } from "../lib/api";

const API_URL =
process.env.NEXT_PUBLIC_API_URL ||
"http://localhost:8000";

export default function ExtractPage() {
const router = useRouter();

const [text, setText] = useState("");
const [result, setResult] = useState<any>(null);
const [error, setError] = useState("");

async function submit() {
setError("");

try {
  const res = await authFetch(
    `${API_URL}/extract`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        text,
      }),
    }
  );

  if (res.status === 401) {
    router.push("/login");
    return;
  }

  if (res.status === 403) {
    setError("Insufficient scope");
    return;
  }

  if (res.status === 422) {
    setError("Validation error");
    return;
  }

  if (res.status === 503) {
    setError("Backend not ready");
    return;
  }

  const data = await res.json();

  setResult(data);
} catch (err) {
  setError("Network error");
}

}

return ( <main> <h1>Extract — Named Entity Recognition</h1>

  <textarea
    value={text}
    onChange={(e) => setText(e.target.value)}
  />

  <button
    onClick={submit}
    disabled={!text}
  >
    Extract
  </button>

  {error && <p>{error}</p>}

  {result?.entities?.map(
    (entity: any, index: number) => (
      <div
        key={index}
        data-testid="entity-span"
      >
        {entity.text} ({entity.label})
      </div>
    )
  )}
</main>

);
}

