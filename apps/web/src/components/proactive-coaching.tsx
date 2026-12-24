import type { AssessmentResponse } from "@/api/generated";

import { AssessmentView } from "./assessment";

export type ProactiveSuggestion = {
  kind: string;
  text: string;
  source?: string;
  fallback?: boolean;
  assessment?: AssessmentResponse | null;
};

const labels: Record<string, string> = {
  response: "Réponse possible",
  argument: "Argument possible",
  contradiction: "Point à vérifier",
  objection: "Objection repérée",
  speaking: "Prise de parole",
  action: "Point d’action",
};

export const ProactiveCoaching = ({ suggestions }: { suggestions: ProactiveSuggestion[] }) => {
  if (suggestions.length === 0) {
    return null;
  }

  return (
    <aside
      aria-label="Suggestions du coach"
      aria-live="polite"
      className="rounded border border-blue-100 bg-blue-50 p-3"
    >
      <h3 className="mb-2 text-sm font-medium text-blue-950">Suggestions discrètes</h3>
      <div className="flex max-h-56 flex-col gap-3 overflow-auto">
        {suggestions.map((suggestion, index) => (
          <div key={`${index}-${suggestion.kind}-${suggestion.text}`}>
            <p className="text-xs font-semibold uppercase tracking-wide text-blue-700">
              {labels[suggestion.kind] ?? "Coach"}
              {suggestion.fallback ? <span className="ml-2 normal-case tracking-normal">· secours local</span> : null}
            </p>
            <p className="mt-1 text-sm text-blue-950">{suggestion.text}</p>
            {suggestion.source && !suggestion.fallback ? (
              <p className="mt-1 text-xs text-blue-600">Source : {suggestion.source}</p>
            ) : null}
            {suggestion.assessment ? (
              <details className="mt-2">
                <summary className="cursor-pointer text-xs">Analyse QHSE/ferroviaire</summary>
                <AssessmentView assessment={suggestion.assessment} />
              </details>
            ) : null}
          </div>
        ))}
      </div>
    </aside>
  );
};
