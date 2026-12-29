export type User = { id: string; name: string; email: string; created_at: string }
export type Workspace = { id: string; name: string; description: string | null; owner_id: string }
export type Dataset = {
  id: string; workspace_id: string; name: string; filename: string
  row_count: number; status: string; created_at: string
}
export type DatasetPreview = {
  dataset: Dataset
  columns: string[]
  preview_rows: (string | number | boolean | null)[][]
  suggested_mapping: Record<string, string | null>
}
export type Overview = {
  themes: Record<string, { phrase: string; count: number }[]>
  workspace_id: string; dataset_id: string | null; dataset_count: number
  total_reviews: number; analyzed_reviews: number; unanalyzed_reviews: number
  average_rating: number | null
  sentiments: { sentiment: string; count: number; percentage: number }[]
}
export type AspectSummary = {
  aspect_name: string; mention_count: number
  sentiments: { sentiment: string; count: number }[]
}
export type Trend = {
  bucket_start: string; total_reviews: number; analyzed_reviews: number; unanalyzed_reviews: number
  positive: number; negative: number; neutral: number; unknown: number
}
export type Review = {
  id: string; dataset_id: string; dataset_name: string; text: string
  rating: number | null; review_date: string | null; product_identifier: string | null
  language: string | null; sentiment: string | null; confidence: number | null
}
export type ReviewPage = { items: Review[]; total: number; page: number; page_size: number; pages: number }
export type Conversation = { id: string; workspace_id: string; dataset_id: string | null; created_at: string; updated_at: string }
export type Citation = { review_id: string; dataset_id: string; dataset_name: string; quote: string; sentiment: string | null; aspects: string[] }
export type AssistantMessage = { id: string; role: string; content: string; created_at: string; metadata_json: Record<string, unknown> | null }
export type ConversationDetail = Conversation & { messages: AssistantMessage[] }
export type AssistantTurn = { conversation_id: string; answer: string; recommendations: string[]; citations: Citation[]; provider: string; model: string | null; provenance: string; user_message: AssistantMessage; assistant_message: AssistantMessage }
export type DistributionItem = { label: string; count: number; percentage: number }
export type EDASummary = {
  workspace_id: string; dataset_id: string | null; total_reviews: number; analyzed_reviews: number
  missing_ratings: number; missing_dates: number; missing_products: number; average_text_length: number
  rating_distribution: DistributionItem[]; language_distribution: DistributionItem[]
  product_distribution: DistributionItem[]; text_length_buckets: DistributionItem[]
}
export type ChurnPrediction = {
  review_id: string; text: string; rating: number | null; sentiment: string | null
  risk_probability: number; risk_level: 'low' | 'medium' | 'high'; reasons: string[]
}
export type ChurnPredictionSummary = {
  workspace_id: string; dataset_id: string | null; model_name: string; method: string
  total_scored: number; high_risk: number; medium_risk: number; low_risk: number
  predictions: ChurnPrediction[]
}
export type ApiError = { detail?: string | { message?: string } }
