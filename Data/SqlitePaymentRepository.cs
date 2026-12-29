using Microsoft.EntityFrameworkCore;
using PaymentQA.Domain;

namespace PaymentQA.Data;

public sealed class SqlitePaymentRepository(PaymentDbContext dbContext) : IPaymentRepository
{
    public async Task<PaymentResponse?> FindByIdempotencyKeyAsync(string idempotencyKey, CancellationToken cancellationToken)
    {
        var payment = await dbContext.Payments.AsNoTracking()
            .SingleOrDefaultAsync(item => item.IdempotencyKey == idempotencyKey, cancellationToken);
        return payment is null ? null : ToResponse(payment);
    }

    public async Task<PaymentResponse?> FindByIdAsync(Guid id, CancellationToken cancellationToken)
    {
        var payment = await dbContext.Payments.AsNoTracking()
            .SingleOrDefaultAsync(item => item.Id == id, cancellationToken);
        return payment is null ? null : ToResponse(payment);
    }

    public async Task<PaymentResponse> CreateAsync(PaymentRequest request, string idempotencyKey, CancellationToken cancellationToken)
    {
        var entity = new PaymentEntity
        {
            Id = Guid.NewGuid(),
            Amount = request.Amount,
            Currency = request.Currency!,
            IdempotencyKey = idempotencyKey,
            CreatedAtUtc = DateTimeOffset.UtcNow
        };

        dbContext.Payments.Add(entity);
        await dbContext.SaveChangesAsync(cancellationToken);
        return ToResponse(entity);
    }

    private static PaymentResponse ToResponse(PaymentEntity entity) =>
        new(entity.Id, entity.Amount, entity.Currency);
}
