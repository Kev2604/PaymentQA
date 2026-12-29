using PaymentQA.Domain;

namespace PaymentQA.Data;

public interface IPaymentRepository
{
    Task<PaymentResponse?> FindByIdempotencyKeyAsync(string ownerId, string idempotencyKey, CancellationToken cancellationToken);
    Task<PaymentResponse?> FindByIdAsync(string ownerId, Guid id, CancellationToken cancellationToken);
    Task<PaymentResponse> CreateAsync(PaymentRequest request, string ownerId, string idempotencyKey, CancellationToken cancellationToken);
}
