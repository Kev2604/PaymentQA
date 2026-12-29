namespace PaymentQA.Domain;

public sealed record PaymentRequest(decimal Amount, string? Currency);

public sealed record PaymentResponse(Guid Id, decimal Amount, string Currency);

public sealed record ErrorResponse(string Code, string Message, string? CorrelationId);

public enum PaymentValidationCode
{
    InvalidAmount,
    InvalidAmountPrecision,
    InvalidCurrency,
    MissingIdempotencyKey
}
