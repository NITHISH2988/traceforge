"""OpenTelemetry GenAI semantic convention attribute names used by TraceForge.

See https://opentelemetry.io/docs/specs/semconv/gen-ai/
"""

GEN_AI_OPERATION_NAME = "gen_ai.operation.name"
GEN_AI_PROVIDER_NAME = "gen_ai.provider.name"
GEN_AI_SYSTEM = "gen_ai.system"
GEN_AI_REQUEST_MODEL = "gen_ai.request.model"
GEN_AI_RESPONSE_MODEL = "gen_ai.response.model"
GEN_AI_RESPONSE_ID = "gen_ai.response.id"
GEN_AI_USAGE_INPUT_TOKENS = "gen_ai.usage.input_tokens"
GEN_AI_USAGE_OUTPUT_TOKENS = "gen_ai.usage.output_tokens"
GEN_AI_TOOL_NAME = "gen_ai.tool.name"
GEN_AI_TOOL_TYPE = "gen_ai.tool.type"
GEN_AI_CONVERSATION_ID = "gen_ai.conversation.id"

ERROR_TYPE = "error.type"

# TraceForge extensions for recovery analysis. Prefixed so they do not collide
# with the GenAI conventions.
TF_SPAN_KIND = "traceforge.span.kind"
TF_RETRY_COUNT = "traceforge.retry.count"
TF_RETRY_ATTEMPT = "traceforge.retry.attempt"
TF_TTFT_MS = "traceforge.llm.ttft_ms"
TF_AGENT_VARIANT = "traceforge.agent.variant"
TF_CHAOS_PROFILE = "traceforge.chaos.profile"
TF_CHAOS_SEED = "traceforge.chaos.seed"
TF_RECOVERED = "traceforge.recovery.recovered"
