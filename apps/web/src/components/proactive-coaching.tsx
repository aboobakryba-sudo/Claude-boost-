import type { AssessmentResponse } from "@/api/generated";

import { AssessmentView } from "./assessment";
import { ProviderTelemetryView } from "./provider-telemetry";

export type ProactiveSuggestion = {
  kind: string;
  text: string;
  source?: string;
  fallback?: boolean;
  assessment?: AssessmentResponse | null;
  latency_ms?: number | null;
  cost_amount?: number | null;
  cost_currency?: string | null;
  cost_note?: string | null;
  upstream_provider?: string | null;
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
            {suggestion.source || suggestion.latency_ms != null || suggestion.cost_amount != null ? (
              <ProviderTelemetryView
                showFallback={false}
                telemetry={{
                  provider: suggestion.source ?? "coach",
                  upstream_provider: suggestion.upstream_provider,
                  latency_ms: suggestion.latency_ms,
                  cost_amount: suggestion.cost_amount,
                  cost_currency: suggestion.cost_currency,
                  cost_note: suggestion.cost_note ?? "non estimé",
                  fallback: suggestion.fallback ?? false,
                }}
              />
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
