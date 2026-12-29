using Microsoft.EntityFrameworkCore;
using PaymentQA.Domain;

namespace PaymentQA.Data;

public sealed class SqlitePaymentRepository(PaymentDbContext dbContext) : IPaymentRepository
{
    public async Task<PaymentResponse?> FindByIdempotencyKeyAsync(string ownerId, string idempotencyKey, CancellationToken cancellationToken)
    {
        var payment = await dbContext.Payments.AsNoTracking()
            .SingleOrDefaultAsync(item => item.OwnerId == ownerId && item.IdempotencyKey == idempotencyKey, cancellationToken);
        return payment is null ? null : ToResponse(payment);
    }

    public async Task<PaymentResponse?> FindByIdAsync(string ownerId, Guid id, CancellationToken cancellationToken)
    {
        var payment = await dbContext.Payments.AsNoTracking()
            .SingleOrDefaultAsync(item => item.OwnerId == ownerId && item.Id == id, cancellationToken);
        return payment is null ? null : ToResponse(payment);
    }

    public async Task<PaymentResponse> CreateAsync(PaymentRequest request, string ownerId, string idempotencyKey, CancellationToken cancellationToken)
    {
        var entity = new PaymentEntity
        {
            Id = Guid.NewGuid(),
            Amount = request.Amount,
            Currency = request.Currency!,
            IdempotencyKey = idempotencyKey,
            OwnerId = ownerId,
            CreatedAtUtc = DateTimeOffset.UtcNow
        };

        dbContext.Payments.Add(entity);
        await dbContext.SaveChangesAsync(cancellationToken);
        return ToResponse(entity);
    }

    private static PaymentResponse ToResponse(PaymentEntity entity) =>
        new(entity.Id, entity.Amount, entity.Currency);
}
