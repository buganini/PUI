/* Minimal stand-in so the SH1106 test builds off Linux. */
#include <stdint.h>
#define SPI_MODE_0 0
struct spi_ioc_transfer { uint64_t tx_buf, rx_buf; uint32_t len, speed_hz; uint16_t delay_usecs; uint8_t bits_per_word, cs_change; uint32_t pad; };
#define SPI_IOC_MESSAGE(n) (0x40006b00u + (n))
#define SPI_IOC_WR_MODE 0x40016b01u
#define SPI_IOC_WR_BITS_PER_WORD 0x40016b03u
#define SPI_IOC_WR_MAX_SPEED_HZ 0x40046b04u
