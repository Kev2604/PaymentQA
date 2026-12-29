using Microsoft.EntityFrameworkCore;

namespace PaymentQA.Data;

public sealed class PaymentDbContext(DbContextOptions<PaymentDbContext> options) : DbContext(options)
{
    public DbSet<PaymentEntity> Payments => Set<PaymentEntity>();

    protected override void OnModelCreating(ModelBuilder modelBuilder)
    {
        modelBuilder.Entity<PaymentEntity>()
            .HasIndex(payment => new { payment.OwnerId, payment.IdempotencyKey })
            .IsUnique();
    }
}
