using PaymentQA.Domain;

namespace PaymentQA.Data;

public interface IPaymentRepository
{
    Task<PaymentResponse?> FindByIdempotencyKeyAsync(string idempotencyKey, CancellationToken cancellationToken);
    Task<PaymentResponse?> FindByIdAsync(Guid id, CancellationToken cancellationToken);
    Task<PaymentResponse> CreateAsync(PaymentRequest request, string idempotencyKey, CancellationToken cancellationToken);
}
