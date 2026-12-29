using System.Globalization;

namespace PaymentQA.Domain;

public static class PaymentValidator
{
    public const decimal MaximumAmount = 1_000_000m;

    public static bool TryValidate(PaymentRequest request, out PaymentValidationCode? code)
    {
        if (request.Amount <= 0 || request.Amount > MaximumAmount)
        {
            code = PaymentValidationCode.InvalidAmount;
            return false;
        }

        if (request.Currency is not ("DOP" or "USD"))
        {
            code = PaymentValidationCode.InvalidCurrency;
            return false;
        }

        if (decimal.Round(request.Amount, 2, MidpointRounding.ToZero) != request.Amount)
        {
            code = PaymentValidationCode.InvalidAmountPrecision;
            return false;
        }

        code = null;
        return true;
    }

    public static string ErrorCode(PaymentValidationCode code) => code switch
    {
        PaymentValidationCode.InvalidAmount => "INVALID_AMOUNT",
        PaymentValidationCode.InvalidAmountPrecision => "INVALID_AMOUNT_PRECISION",
        PaymentValidationCode.InvalidCurrency => "INVALID_CURRENCY",
        PaymentValidationCode.MissingIdempotencyKey => "MISSING_IDEMPOTENCY_KEY",
        _ => "INVALID_REQUEST"
    };
}
