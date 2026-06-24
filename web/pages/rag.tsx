import { useState } from "react";
import { useRouter } from "next/router";
import { authFetch } from "../lib/api";

const API_URL =
process.env.NEXT_PUBLIC_API_URL ||
"http://localhost:8000";

export default function RagPage() {
const router = useRouter();

const [question, setQuestion] = useState("");
const [result, setResult] = useState<any>(null);
const [error, setError] = useState("");
const [loading, setLoading] = useState(false);

async function submit() {
setLoading(true);
setError("");
setResult(null);

try {
  const res = await authFetch(
    `${API_URL}/rag/answer`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        question,
        k: 4,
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
} catch {
  setError("Network error");
} finally {
  setLoading(false);
}

}

return ( <main> <h1>RAG — Cited Answer</h1>

  <input
    value={question}
    onChange={(e) =>
      setQuestion(e.target.value)
    }
    placeholder="Ask a recipe question..."
  />

  <button
    onClick={submit}
    disabled={!question || loading}
  >
    {loading ? "Loading..." : "Ask"}
  </button>

  {error && <p>{error}</p>}

  {result && (
    <>
      <h2>Answer</h2>

      <p>{result.answer}</p>

      <h2>Citations</h2>

      {result.citations?.map(
        (citation: any, index: number) => (
          <span
            key={index}
            data-testid="citation-marker"
            style={{
              marginRight: "10px",
            }}
          >
            [{index + 1}]
          </span>
        )
      )}

      <p>
        Confidence: {result.confidence}
      </p>
    </>
  )}
</main>

);
}
