using System.Security.Cryptography;
using Microsoft.EntityFrameworkCore;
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

var databasePath = builder.Configuration["PAYMENT_DB_PATH"];
if (string.IsNullOrWhiteSpace(databasePath))
    databasePath = Path.Combine(builder.Environment.ContentRootPath, "payments.db");

builder.Services.AddDbContext<PaymentDbContext>(options =>
    options.UseSqlite($"Data Source={databasePath}"));
builder.Services.AddScoped<IPaymentRepository, SqlitePaymentRepository>();
builder.Services.AddOpenApi();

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

    app.Logger.LogInformation("Request {Method} {Path} CorrelationId={CorrelationId}",
        context.Request.Method, context.Request.Path, correlationId);

    await next();
});

app.MapOpenApi();

app.MapGet("/health", () =>
    Results.Ok(new
    {
        status = "ready",
        environment = app.Environment.EnvironmentName,
        utc = DateTimeOffset.UtcNow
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
    if (!IsAuthorized(context, apiKey))
        return Results.Json(new ErrorResponse("UNAUTHORIZED", "A valid API key is required.", context.Response.Headers["X-Correlation-ID"]), statusCode: 401);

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

    var existing = await repository.FindByIdempotencyKeyAsync(idempotencyKey, cancellationToken);
    if (existing is not null)
    {
        if (existing.Amount != request.Amount || existing.Currency != request.Currency)
            return Results.Json(new ErrorResponse("IDEMPOTENCY_CONFLICT", "The idempotency key was already used with different data.", context.Response.Headers["X-Correlation-ID"]), statusCode: 409);
        return Results.Ok(existing);
    }

    try
    {
        var created = await repository.CreateAsync(request, idempotencyKey, cancellationToken);
        return Results.Created($"/payments/{created.Id}", created);
    }
    catch (DbUpdateException)
    {
        var concurrent = await repository.FindByIdempotencyKeyAsync(idempotencyKey, cancellationToken);
        if (concurrent is not null)
            return Results.Ok(concurrent);
        throw;
    }
})
.WithName("CreatePayment")
.WithSummary("Creates a synthetic payment")
.WithTags("Payments");

app.MapGet("/payments/{id:guid}", async (
    HttpContext context,
    Guid id,
    IPaymentRepository repository,
    CancellationToken cancellationToken) =>
{
    if (!IsAuthorized(context, apiKey))
        return Results.Json(new ErrorResponse("UNAUTHORIZED", "A valid API key is required.", context.Response.Headers["X-Correlation-ID"]), statusCode: 401);

    var payment = await repository.FindByIdAsync(id, cancellationToken);
    if (payment is null)
        return Results.Json(new ErrorResponse("NOT_FOUND", "Payment was not found.", context.Response.Headers["X-Correlation-ID"]), statusCode: 404);
    return Results.Ok(payment);
})
.WithName("GetPayment")
.WithSummary("Gets a synthetic payment")
.WithTags("Payments");

app.Run();

static bool IsAuthorized(HttpContext context, string apiKey)
{
    if (!context.Request.Headers.TryGetValue("X-API-Key", out var supplied))
        return false;
    var suppliedKey = supplied.FirstOrDefault() ?? "";
    return CryptographicOperations.FixedTimeEquals(
        System.Text.Encoding.UTF8.GetBytes(suppliedKey),
        System.Text.Encoding.UTF8.GetBytes(apiKey));
}

public partial class Program;
