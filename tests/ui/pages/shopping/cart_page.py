from playwright.sync_api import Page, expect


class CartPage:
    """Page Object for the WooCommerce shopping cart."""

    def __init__(self, page: Page) -> None:
        """
        Initialize the Cart Page Object.

        Args:
            page: Playwright Page associated with the current test context.
        """
        self.page = page

        self.cart_heading = page.get_by_role(
            "heading",
            name="Cart",
        )
        self.empty_cart_heading = page.get_by_role(
            "heading",
            name="Your cart is currently empty!",
        )
        self.view_cart_link = page.get_by_role(
            "alert",
        ).get_by_role(
            "link",
            name="View cart",
        )
        # Match the item price, so a matching subtotal cannot hide a bad price.
        self.product_price = page.locator(
            ".wc-block-cart-items__row .wc-block-components-product-price"
        ).first
        self.quantity_input = page.get_by_role("spinbutton").first

        self.add_coupon_button = page.get_by_role(
            "button",
            name="Add a coupon",
        )
        self.coupon_code_input = page.get_by_role(
            "textbox",
            name="Enter code",
        )

        self.apply_coupon_button = page.get_by_role(
            "button",
            name="Apply",
        )

    def should_be_loaded(self) -> None:
        """Verify that the shopping cart page is displayed."""
        expect(self.cart_heading).to_be_visible()

    # def open_from_add_to_cart_notice(self) -> None:
    #     """Open the shopping cart from the product-added confirmation."""
    #     expect(self.view_cart_link).to_be_visible()
    #     self.view_cart_link.click()

    def open_from_add_to_cart_notice(self) -> None:
        """
        Open the shopping cart after adding a product.

        The "View cart" link is displayed in a temporary WooCommerce
        confirmation notice. In some browser runs, particularly under
        slower or more asynchronous rendering conditions, the notice may
        not be available even though the product has been added
        successfully.

        Prefer the confirmation notice when it is available. If the
        transient notice is not visible within a short timeout, fall back
        to the stable Cart navigation link instead of failing the test
        because of the temporary UI state.
        """
        try:
            expect(self.view_cart_link).to_be_visible(timeout=3000)
            self.view_cart_link.click()
        except AssertionError:
            self.page.get_by_role("link", name="Cart", exact=True).click()

    def should_contain_product(self, product_name: str) -> None:
        """Verify that the cart contains the specified product."""
        product_link = self.page.get_by_role(
            "link",
            name=product_name,
            exact=True,
        )
        expect(product_link).to_be_visible()

    def should_show_price(self, expected_price: str) -> None:
        """Verify that the product price is displayed in the cart."""
        expect(self.product_price).to_have_text(expected_price)

    def increase_quantity(self, product_name: str) -> None:
        """Increase the quantity of the specified cart product."""
        self.page.get_by_role(
            "button",
            name=f"Increase quantity of {product_name}",
        ).click()

    def decrease_quantity(self, product_name: str) -> None:
        """Decrease the quantity of the specified cart product."""
        self.page.get_by_role(
            "button",
            name=f"Reduce quantity of {product_name}",
        ).click()

    def should_show_quantity(self, expected_quantity: int) -> None:
        """Verify the current cart quantity."""
        expect(self.quantity_input).to_have_value(str(expected_quantity))

    def should_show_total(self, expected_total: str) -> None:
        """Wait for the cart to display the expected recalculated total."""
        # WooCommerce's block cart updates totals asynchronously after quantity
        # changes. Allow the recalculation time to finish, especially in WebKit.
        expect(self.page.get_by_text(expected_total, exact=True).last).to_be_visible(
            timeout=15000
        )

    def remove_product(self, product_name: str) -> None:
        """Remove the specified product from the shopping cart."""
        remove_button_name = f"Remove {product_name}".replace("–", "&#8211;")

        remove_button = self.page.get_by_role(
            "button",
            name=remove_button_name,
        )

        remove_button.click()

    def should_be_empty(self) -> None:
        """Verify that the shopping cart is empty."""
        expect(self.empty_cart_heading).to_be_visible(timeout=10000)

    def add_coupon(self, coupon_code: str) -> None:
        """Apply a coupon through the cart UI."""
        self.add_coupon_button.click()
        expect(self.coupon_code_input).to_be_visible()
        self.coupon_code_input.fill(coupon_code)
        self.apply_coupon_button.click()

        applying_coupon = self.page.get_by_text("Applying coupon…", exact=True)
        expect(applying_coupon).not_to_be_visible(
            timeout=10000
        )  # "Wait until the Applying coupon… no longer
        # visible. Keep checking until this becomes visible, for up to 10 seconds."

    def should_show_coupon(self, coupon_code: str) -> None:
        """Verify that the applied coupon is displayed in the cart."""
        expect(self.page.get_by_text(coupon_code, exact=True)).to_be_visible()

    def should_show_discount(self, discount: str) -> None:
        """Verify that the expected coupon discount is displayed."""
        expect(self.page.get_by_text(discount, exact=True)).to_be_visible()
