using System.ComponentModel.DataAnnotations;

namespace PaymentQA.Data;

public sealed class PaymentEntity
{
    [Key]
    public Guid Id { get; set; }

    [Required]
    [MaxLength(3)]
    public string Currency { get; set; } = "";

    public decimal Amount { get; set; }

    [Required]
    [MaxLength(128)]
    public string IdempotencyKey { get; set; } = "";

    [Required]
    [MaxLength(64)]
    public string OwnerId { get; set; } = "";

    public DateTimeOffset CreatedAtUtc { get; set; }
}
