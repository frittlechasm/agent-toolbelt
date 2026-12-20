package shop;

import java.util.List;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.stereotype.Service;

@SpringBootApplication
class Store {}

@Service
class Checkout {
    private final List<PriceRule> rules;

    Checkout(List<PriceRule> rules) {
        this.rules = rules;
    }

    int total(int subtotal) {
        return rules.stream().mapToInt(rule -> rule.adjustment(subtotal)).sum() + subtotal;
    }

    private int discounted(int subtotal) {
        return subtotal - 100;
    }
}
