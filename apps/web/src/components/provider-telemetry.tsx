import type { ProviderTelemetry } from "@/api/generated";

const formatCost = (amount: number, currency: string | null | undefined): string => {
  if (!currency) {
    return amount.toFixed(6);
  }
  try {
    return new Intl.NumberFormat("fr-FR", { style: "currency", currency }).format(amount);
  } catch {
    return `${amount.toFixed(6)} ${currency}`;
  }
};

export const ProviderTelemetryView = ({
  telemetry,
  showFallback = true,
}: {
  telemetry: ProviderTelemetry;
  showFallback?: boolean;
}) => (
  <div className="mt-2 text-xs text-gray-500" aria-label="Télémétrie du fournisseur">
    <p>
      Fournisseur : <span className="font-medium text-gray-700">{telemetry.provider}</span>
      {telemetry.upstream_provider && telemetry.upstream_provider !== telemetry.provider
        ? ` · upstream : ${telemetry.upstream_provider}`
        : ""}
      {showFallback && telemetry.fallback ? " · secours local" : ""}
    </p>
    <p>
      Latence : {telemetry.latency_ms == null ? "non mesurée" : `${Math.round(telemetry.latency_ms)} ms`} · Coût :
      {telemetry.cost_amount == null
        ? " non estimé"
        : ` ${formatCost(telemetry.cost_amount, telemetry.cost_currency)}`}
    </p>
    <p>{telemetry.cost_note}</p>
  </div>
);
