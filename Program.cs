using System.Security.Cryptography;
using System.Threading.RateLimiting;
using Microsoft.EntityFrameworkCore;
using Microsoft.AspNetCore.RateLimiting;
using PaymentQA.Data;
using PaymentQA.Domain;

var builder = WebApplication.CreateBuilder(args);

builder.WebHost.ConfigureKestrel(options =>
{
    options.Limits.MaxRequestBodySize = 1_024;
});

var apiKey = builder.Configuration["PAYMENT_API_KEY"];
if (builder.Environment.IsProduction() && string.IsNullOrWhiteSpace(apiKey))
    throw new InvalidOperationException("PAYMENT_API_KEY is required in Production.");
apiKey ??= "local-development-key";
var authorizedKeys = GetAuthorizedKeys(apiKey, builder.Configuration["PAYMENT_API_KEYS"]);

var databasePath = builder.Configuration["PAYMENT_DB_PATH"];
if (string.IsNullOrWhiteSpace(databasePath))
    databasePath = Path.Combine(builder.Environment.ContentRootPath, "payments.db");

builder.Services.AddDbContext<PaymentDbContext>(options =>
    options.UseSqlite($"Data Source={databasePath}"));
builder.Services.AddScoped<IPaymentRepository, SqlitePaymentRepository>();
builder.Services.AddOpenApi();
builder.Services.AddRateLimiter(options =>
{
    options.RejectionStatusCode = StatusCodes.Status429TooManyRequests;
    options.AddFixedWindowLimiter("payments", limiter =>
    {
        limiter.PermitLimit = 60;
        limiter.Window = TimeSpan.FromMinutes(1);
        limiter.QueueLimit = 0;
        limiter.AutoReplenishment = true;
    });
});

var app = builder.Build();

using (var scope = app.Services.CreateScope())
{
    var db = scope.ServiceProvider.GetRequiredService<PaymentDbContext>();
    await db.Database.EnsureCreatedAsync();
}

app.Use(async (context, next) =>
{
    var correlationId = context.Request.Headers["X-Correlation-ID"].FirstOrDefault();
    if (string.IsNullOrWhiteSpace(correlationId))
        correlationId = Guid.NewGuid().ToString("N");

    context.Response.Headers["X-Correlation-ID"] = correlationId;
    context.Response.Headers["X-Content-Type-Options"] = "nosniff";
    context.Response.Headers["X-Frame-Options"] = "DENY";
    context.Response.Headers["Referrer-Policy"] = "no-referrer";
    context.Response.Headers["Content-Security-Policy"] = "default-src 'none'; frame-ancestors 'none'";

    if (context.Request.Path.StartsWithSegments("/payments"))
    {
        context.Response.Headers["Cache-Control"] = "no-store";
        context.Response.Headers["Pragma"] = "no-cache";
    }

    app.Logger.LogInformation("Request {Method} {Path} CorrelationId={CorrelationId}",
        context.Request.Method, context.Request.Path, correlationId);

    await next();
});

if (app.Environment.IsProduction())
{
    app.UseHsts();
    app.UseHttpsRedirection();
}
app.UseRateLimiter();

app.MapOpenApi();

app.MapGet("/health", () =>
    Results.Ok(new
    {
        status = "ready"
    }))
    .WithName("Health")
    .WithSummary("Returns API readiness")
    .WithTags("Health");

app.MapPost("/payments", async (
    HttpContext context,
    PaymentRequest request,
    IPaymentRepository repository,
    CancellationToken cancellationToken) =>
{
    if (!IsAuthorized(context, authorizedKeys))
        return Results.Json(new ErrorResponse("UNAUTHORIZED", "A valid API key is required.", context.Response.Headers["X-Correlation-ID"]), statusCode: 401);

    var ownerId = GetOwnerId(context);

    if (!context.Request.Headers.TryGetValue("Idempotency-Key", out var idempotencyHeader))
    {
        return Results.Json(new ErrorResponse("MISSING_IDEMPOTENCY_KEY", "Idempotency-Key is required.", context.Response.Headers["X-Correlation-ID"]), statusCode: 400);
    }

    var idempotencyKey = idempotencyHeader.FirstOrDefault()?.Trim();
    if (string.IsNullOrWhiteSpace(idempotencyKey) || idempotencyKey.Length > 128)
        return Results.Json(new ErrorResponse("INVALID_IDEMPOTENCY_KEY", "Idempotency-Key must contain 1 to 128 characters.", context.Response.Headers["X-Correlation-ID"]), statusCode: 400);

    if (!PaymentValidator.TryValidate(request, out var validationCode))
    {
        var code = PaymentValidator.ErrorCode(validationCode!.Value);
        return Results.Json(new ErrorResponse(code, "Payment request validation failed.", context.Response.Headers["X-Correlation-ID"]), statusCode: 422);
    }

    var existing = await repository.FindByIdempotencyKeyAsync(ownerId, idempotencyKey, cancellationToken);
    if (existing is not null)
        return IdempotencyResult(existing, request, context);

    try
    {
        var created = await repository.CreateAsync(request, ownerId, idempotencyKey, cancellationToken);
        return Results.Created($"/payments/{created.Id}", created);
    }
    catch (DbUpdateException)
    {
        var concurrent = await repository.FindByIdempotencyKeyAsync(ownerId, idempotencyKey, cancellationToken);
        if (concurrent is not null)
            return IdempotencyResult(concurrent, request, context);
        throw;
    }
})
.RequireRateLimiting("payments")
.WithName("CreatePayment")
.WithSummary("Creates a synthetic payment")
.WithTags("Payments");

app.MapGet("/payments/{id:guid}", async (
    HttpContext context,
    Guid id,
    IPaymentRepository repository,
    CancellationToken cancellationToken) =>
{
    if (!IsAuthorized(context, authorizedKeys))
        return Results.Json(new ErrorResponse("UNAUTHORIZED", "A valid API key is required.", context.Response.Headers["X-Correlation-ID"]), statusCode: 401);

    var ownerId = GetOwnerId(context);
    var payment = await repository.FindByIdAsync(ownerId, id, cancellationToken);
    if (payment is null)
        return Results.Json(new ErrorResponse("NOT_FOUND", "Payment was not found.", context.Response.Headers["X-Correlation-ID"]), statusCode: 404);
    return Results.Ok(payment);
})
.RequireRateLimiting("payments")
.WithName("GetPayment")
.WithSummary("Gets a synthetic payment")
.WithTags("Payments");

app.Run();

static bool IsAuthorized(HttpContext context, IReadOnlyCollection<string> authorizedKeys)
{
    if (!context.Request.Headers.TryGetValue("X-API-Key", out var supplied))
        return false;
    var suppliedKey = supplied.FirstOrDefault() ?? "";
    foreach (var authorizedKey in authorizedKeys)
    {
        if (CryptographicOperations.FixedTimeEquals(
            System.Text.Encoding.UTF8.GetBytes(suppliedKey),
            System.Text.Encoding.UTF8.GetBytes(authorizedKey)))
            return true;
    }
    return false;
}

static IReadOnlyCollection<string> GetAuthorizedKeys(string primaryKey, string? additionalKeys)
{
    var keys = new List<string> { primaryKey };
    if (!string.IsNullOrWhiteSpace(additionalKeys))
    {
        keys.AddRange(additionalKeys.Split(';', StringSplitOptions.RemoveEmptyEntries | StringSplitOptions.TrimEntries));
    }
    return keys;
}

static string GetOwnerId(HttpContext context)
{
    var suppliedKey = context.Request.Headers["X-API-Key"].FirstOrDefault() ?? "";
    var hash = SHA256.HashData(System.Text.Encoding.UTF8.GetBytes(suppliedKey));
    return Convert.ToHexString(hash);
}

static IResult IdempotencyResult(PaymentResponse existing, PaymentRequest request, HttpContext context)
{
    if (existing.Amount != request.Amount || existing.Currency != request.Currency)
        return Results.Json(new ErrorResponse("IDEMPOTENCY_CONFLICT", "The idempotency key was already used with different data.", context.Response.Headers["X-Correlation-ID"]), statusCode: 409);
    return Results.Ok(existing);
}

public partial class Program;
