package shop;

import org.springframework.context.annotation.Profile;
import org.springframework.stereotype.Component;

interface PriceRule {
    int adjustment(int subtotal);
}

@Component
class HandlingFee implements PriceRule {
    public int adjustment(int subtotal) {
        return 50;
    }
}

@Component
@Profile("partner")
class VolumeDiscount implements PriceRule {
    public int adjustment(int subtotal) {
        return subtotal >= 1000 ? -100 : 0;
    }
}
