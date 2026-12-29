using PaymentQA.Domain;
using Xunit;

namespace PaymentQA.Tests;

public sealed class PaymentValidatorTests
{
    [Theory]
    [InlineData(0, "DOP", "InvalidAmount")]
    [InlineData(-1, "USD", "InvalidAmount")]
    [InlineData(1000001, "DOP", "InvalidAmount")]
    [InlineData(0.001, "USD", "InvalidAmountPrecision")]
    [InlineData(10, "EUR", "InvalidCurrency")]
    [InlineData(10, "usd", "InvalidCurrency")]
    public void RejectsInvalidRequests(decimal amount, string currency, string expectedCode)
    {
        var valid = PaymentValidator.TryValidate(new PaymentRequest(amount, currency), out var code);

        Assert.False(valid);
        Assert.Equal(expectedCode, code?.ToString());
    }

    [Theory]
    [InlineData(0.01, "USD")]
    [InlineData(150.25, "DOP")]
    [InlineData(1000000, "USD")]
    public void AcceptsValidRequests(decimal amount, string currency)
    {
        var valid = PaymentValidator.TryValidate(new PaymentRequest(amount, currency), out var code);

        Assert.True(valid);
        Assert.Null(code);
    }
}
