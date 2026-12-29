using System.Net;
using System.Net.Http.Json;
using Microsoft.AspNetCore.Hosting;
using Microsoft.AspNetCore.Mvc.Testing;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using PaymentQA.Data;
using Xunit;

namespace PaymentQA.Tests;

public sealed class PaymentApiTests : IClassFixture<PaymentWebApplicationFactory>
{
    private readonly HttpClient client;
    private readonly PaymentWebApplicationFactory factory;

    public PaymentApiTests(PaymentWebApplicationFactory factory)
    {
        this.factory = factory;
        client = factory.CreateClient();
        client.DefaultRequestHeaders.Add("X-API-Key", "test-api-key");
    }

    [Fact]
    public async Task HealthIsReadyAndHasSecurityHeaders()
    {
        var response = await client.GetAsync("/health");

        Assert.Equal(HttpStatusCode.OK, response.StatusCode);
        Assert.Equal("nosniff", response.Headers.GetValues("X-Content-Type-Options").Single());
        Assert.Equal("DENY", response.Headers.GetValues("X-Frame-Options").Single());
    }

    [Fact]
    public async Task CreateAndLookupPayment()
    {
        client.DefaultRequestHeaders.Add("Idempotency-Key", Guid.NewGuid().ToString());
        var create = await client.PostAsJsonAsync("/payments", new { amount = 150.25m, currency = "DOP" });

        Assert.Equal(HttpStatusCode.Created, create.StatusCode);
        var payment = await create.Content.ReadFromJsonAsync<PaymentResult>();
        Assert.NotNull(payment);

        var lookup = await client.GetAsync($"/payments/{payment!.Id}");
        Assert.Equal(HttpStatusCode.OK, lookup.StatusCode);
    }

    [Fact]
    public async Task RepeatedIdempotencyKeyReturnsExistingPayment()
    {
        var key = Guid.NewGuid().ToString();
        client.DefaultRequestHeaders.Add("Idempotency-Key", key);

        var first = await client.PostAsJsonAsync("/payments", new { amount = 10m, currency = "USD" });
        var firstPayment = await first.Content.ReadFromJsonAsync<PaymentResult>();

        var second = await client.PostAsJsonAsync("/payments", new { amount = 10m, currency = "USD" });
        var secondPayment = await second.Content.ReadFromJsonAsync<PaymentResult>();

        Assert.Equal(firstPayment!.Id, secondPayment!.Id);
    }

    [Fact]
    public async Task ReusedIdempotencyKeyWithDifferentPayloadReturnsConflict()
    {
        var key = Guid.NewGuid().ToString();
        client.DefaultRequestHeaders.Add("Idempotency-Key", key);

        var first = await client.PostAsJsonAsync("/payments", new { amount = 10m, currency = "USD" });
        Assert.Equal(HttpStatusCode.Created, first.StatusCode);

        var conflicting = await client.PostAsJsonAsync("/payments", new { amount = 20m, currency = "USD" });
        var error = await conflicting.Content.ReadFromJsonAsync<ErrorResult>();

        Assert.Equal(HttpStatusCode.Conflict, conflicting.StatusCode);
        Assert.Equal("IDEMPOTENCY_CONFLICT", error!.Code);
    }

    [Theory]
    [InlineData(-1, "DOP", "INVALID_AMOUNT")]
    [InlineData(0.001, "USD", "INVALID_AMOUNT_PRECISION")]
    [InlineData(10, "EUR", "INVALID_CURRENCY")]
    public async Task RejectsInvalidPayment(decimal amount, string currency, string code)
    {
        client.DefaultRequestHeaders.Add("Idempotency-Key", Guid.NewGuid().ToString());
        var response = await client.PostAsJsonAsync("/payments", new { amount, currency });
        var error = await response.Content.ReadFromJsonAsync<ErrorResult>();

        Assert.Equal(HttpStatusCode.UnprocessableEntity, response.StatusCode);
        Assert.Equal(code, error!.Code);
    }

    [Fact]
    public async Task RequiresAuthenticationAndIdempotencyKey()
    {
        var unauthenticated = factory.CreateClient();
        unauthenticated.DefaultRequestHeaders.Add("Idempotency-Key", "unauthenticated");
        var unauthorized = await unauthenticated.PostAsJsonAsync("/payments", new { amount = 10m, currency = "USD" });
        Assert.Equal(HttpStatusCode.Unauthorized, unauthorized.StatusCode);

        client.DefaultRequestHeaders.Remove("Idempotency-Key");
        var missingKey = await client.PostAsJsonAsync("/payments", new { amount = 10m, currency = "USD" });
        Assert.Equal(HttpStatusCode.BadRequest, missingKey.StatusCode);
    }

    [Fact]
    public async Task UnauthenticatedLookupReturnsUnauthorized()
    {
        var unauthenticated = factory.CreateClient();
        var response = await unauthenticated.GetAsync("/payments/00000000-0000-0000-0000-000000000000");
        var error = await response.Content.ReadFromJsonAsync<ErrorResult>();

        Assert.Equal(HttpStatusCode.Unauthorized, response.StatusCode);
        Assert.Equal("UNAUTHORIZED", error!.Code);
    }

    [Theory]
    [InlineData(" ", "INVALID_IDEMPOTENCY_KEY")]
    public async Task RejectsInvalidIdempotencyKeyLength(string key, string code)
    {
        client.DefaultRequestHeaders.Add("Idempotency-Key", key);
        var response = await client.PostAsJsonAsync("/payments", new { amount = 10m, currency = "USD" });
        var error = await response.Content.ReadFromJsonAsync<ErrorResult>();

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        Assert.Equal(code, error!.Code);
    }

    [Fact]
    public async Task Rejects129CharacterIdempotencyKey()
    {
        client.DefaultRequestHeaders.Add("Idempotency-Key", new string('A', 129));
        var response = await client.PostAsJsonAsync("/payments", new { amount = 10m, currency = "USD" });
        var error = await response.Content.ReadFromJsonAsync<ErrorResult>();

        Assert.Equal(HttpStatusCode.BadRequest, response.StatusCode);
        Assert.Equal("INVALID_IDEMPOTENCY_KEY", error!.Code);
    }

    [Fact]
    public async Task Accepts128CharacterIdempotencyKey()
    {
        client.DefaultRequestHeaders.Add("Idempotency-Key", new string('A', 128));
        var response = await client.PostAsJsonAsync("/payments", new { amount = 10m, currency = "USD" });

        Assert.True(response.StatusCode is HttpStatusCode.Created or HttpStatusCode.OK);
    }

    [Fact]
    public async Task DifferentOwnersCannotReuseOrLookupEachOthersPayment()
    {
        var key = Guid.NewGuid().ToString();
        client.DefaultRequestHeaders.Add("Idempotency-Key", key);
        var first = await client.PostAsJsonAsync("/payments", new { amount = 10m, currency = "USD" });
        var firstPayment = await first.Content.ReadFromJsonAsync<PaymentResult>();

        var other = factory.CreateClient();
        other.DefaultRequestHeaders.Add("X-API-Key", "other-api-key");
        other.DefaultRequestHeaders.Add("Idempotency-Key", key);

        var repeated = await other.PostAsJsonAsync("/payments", new { amount = 10m, currency = "USD" });
        var repeatedPayment = await repeated.Content.ReadFromJsonAsync<PaymentResult>();
        Assert.Equal(HttpStatusCode.Created, repeated.StatusCode);
        Assert.NotEqual(firstPayment!.Id, repeatedPayment!.Id);

        var lookup = await other.GetAsync($"/payments/{firstPayment.Id}");
        Assert.Equal(HttpStatusCode.NotFound, lookup.StatusCode);
    }

    [Fact]
    public async Task PaymentResponsesDisableCaching()
    {
        client.DefaultRequestHeaders.Add("Idempotency-Key", Guid.NewGuid().ToString());
        var create = await client.PostAsJsonAsync("/payments", new { amount = 10m, currency = "USD" });

        Assert.Equal("no-store", create.Headers.GetValues("Cache-Control").Single());
        Assert.Equal("no-cache", create.Headers.GetValues("Pragma").Single());
    }

    [Fact]
    public async Task UnknownPaymentReturnsNotFoundContract()
    {
        var response = await client.GetAsync("/payments/00000000-0000-0000-0000-000000000000");
        var error = await response.Content.ReadFromJsonAsync<ErrorResult>();

        Assert.Equal(HttpStatusCode.NotFound, response.StatusCode);
        Assert.Equal("NOT_FOUND", error!.Code);
    }

    private sealed record PaymentResult(Guid Id, decimal Amount, string Currency);
    private sealed record ErrorResult(string Code, string Message, string? CorrelationId);
}

public sealed class PaymentWebApplicationFactory : WebApplicationFactory<Program>
{
    private readonly string databasePath = Path.Combine(Path.GetTempPath(), $"PaymentQA-{Guid.NewGuid():N}.db");

    protected override void ConfigureWebHost(IWebHostBuilder builder)
    {
        builder.UseEnvironment("Development");
        builder.UseSetting("PAYMENT_API_KEY", "test-api-key");
        builder.UseSetting("PAYMENT_API_KEYS", "test-api-key;other-api-key");
        builder.UseSetting("PAYMENT_DB_PATH", databasePath);

        builder.ConfigureServices(services =>
        {
            var descriptor = services.SingleOrDefault(service =>
                service.ServiceType == typeof(DbContextOptions<PaymentDbContext>));
            if (descriptor is not null)
                services.Remove(descriptor);

            services.AddDbContext<PaymentDbContext>(options =>
                options.UseSqlite($"Data Source={databasePath}"));
        });
    }
}
