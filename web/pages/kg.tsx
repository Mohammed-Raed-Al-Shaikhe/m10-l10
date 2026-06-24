import { useState } from "react";
import { useRouter } from "next/router";
import { authFetch } from "../lib/api";

const API_URL =
process.env.NEXT_PUBLIC_API_URL ||
"http://localhost:8000";

export default function KgPage() {
const router = useRouter();

const [question, setQuestion] = useState("");
const [result, setResult] = useState<any>(null);
const [error, setError] = useState("");

async function submit() {
setError("");
setResult(null);

try {
  const res = await authFetch(
    `${API_URL}/kg/query`,
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
      },
      body: JSON.stringify({
        question,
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
    const data = await res.json();

    if (
      data.detail &&
      data.detail.supported_patterns
    ) {
      setError(
        "Supported patterns: " +
          data.detail.supported_patterns.join(", ")
      );
    } else {
      setError("Unsupported question");
    }

    return;
  }

  const data = await res.json();
  setResult(data);
} catch {
  setError("Network error");
}

}

return ( <main> <h1>Knowledge Graph — Recipe Query</h1>

  <input
    value={question}
    onChange={(e) => setQuestion(e.target.value)}
    placeholder="e.g. Find Sichuan recipes"
  />

  <button
    onClick={submit}
    disabled={!question}
  >
    Ask
  </button>

  {error && <p>{error}</p>}

  {result && (
    <>
      <h2>Cypher</h2>

      <pre>{result.cypher}</pre>

      <h2>Results</h2>

      <table>
        <tbody>
          {result.rows?.map(
            (row: any, index: number) => (
              <tr
                key={index}
                data-testid="kg-row"
              >
                <td>
                  {JSON.stringify(row)}
                </td>
              </tr>
            )
          )}
        </tbody>
      </table>
    </>
  )}
</main>

);
}
