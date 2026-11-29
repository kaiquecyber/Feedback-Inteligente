from typing import TypedDict, Literal

class FeedbackState(TypedDict, total=False): #O total=False torna todos os campos opcionais. Isso é necessário porque, no início, só comment existe. Os outros nascem conforme os nodes rodam.
    comment: str
    cleaned_comment: str
    sentiment: Literal["positive", "negative", "neutro"]
    summary: str
    needs_review: bool