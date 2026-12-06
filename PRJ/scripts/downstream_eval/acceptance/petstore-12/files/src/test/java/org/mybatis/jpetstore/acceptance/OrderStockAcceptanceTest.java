package org.mybatis.jpetstore.acceptance;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;

import java.util.ArrayList;

import javax.sql.DataSource;

import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.context.ApplicationContext;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.ContextConfiguration;
import org.springframework.test.context.junit.jupiter.SpringExtension;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.setup.MockMvcBuilders;
import org.springframework.web.servlet.view.InternalResourceViewResolver;
import org.mybatis.jpetstore.domain.Account;
import org.mybatis.jpetstore.domain.Cart;
import org.mybatis.jpetstore.domain.Item;
import org.mybatis.jpetstore.domain.Order;
import org.mybatis.jpetstore.service.CatalogService;
import org.mybatis.jpetstore.web.controllers.AccountController;
import org.mybatis.jpetstore.web.controllers.OrderController;
import org.springframework.mock.web.MockHttpSession;
import org.springframework.test.web.servlet.MvcResult;

/**
 * petstore-12: completing an order deducts exactly the ordered quantities from stock, and an order that needs more
 * than the remaining stock is refused without changing stock or saving the order.
 */
@ExtendWith(SpringExtension.class)
@ContextConfiguration(locations = "file:src/main/webapp/WEB-INF/applicationContext.xml")
@DirtiesContext(classMode = DirtiesContext.ClassMode.AFTER_EACH_TEST_METHOD)
class OrderStockAcceptanceTest {

  @Autowired
  private ApplicationContext context;

  @Autowired
  private DataSource dataSource;

  private JdbcTemplate jdbc() {
    return new JdbcTemplate(dataSource);
  }

  private MockMvc mvc(Class<?> controllerType) {
    Object controller = context.getAutowireCapableBeanFactory().createBean(controllerType);
    return MockMvcBuilders.standaloneSetup(controller)
        .setViewResolvers(new InternalResourceViewResolver("/WEB-INF/jsp/", ".jsp")).build();
  }

  /** Builds the order the checkout pages put in the session, for the sample account "j2ee". */
  private Order orderFor(Object... itemIdAndQuantity) {
    CatalogService catalogService = context.getBean(CatalogService.class);
    Cart cart = new Cart();
    for (int i = 0; i < itemIdAndQuantity.length; i += 2) {
      String itemId = (String) itemIdAndQuantity[i];
      Item item = catalogService.getItem(itemId);
      cart.addItem(item, true);
      cart.setQuantityByItemId(itemId, (Integer) itemIdAndQuantity[i + 1]);
    }
    Order order = new Order();
    order.initOrder(account(), cart);
    return order;
  }

  private static Account account() {
    Account account = new Account();
    account.setUsername("j2ee");
    account.setFirstName("ABC");
    account.setLastName("XYX");
    account.setAddress1("901 San Antonio Road");
    account.setAddress2("MS UCUP02-206");
    account.setCity("Palo Alto");
    account.setState("CA");
    account.setZip("94303");
    account.setCountry("USA");
    return account;
  }

  /** Submits the final "confirm" step of checkout for the given session order. */
  private MvcResult confirm(Order order) throws Exception {
    MockHttpSession session = new MockHttpSession();
    session.setAttribute("order", order);
    session.setAttribute("accountBean", new AccountController.AccountSession(account(), new ArrayList<>(), true));
    return mvc(OrderController.class).perform(post("/order/new").param("confirmed", "true").session(session))
        .andReturn();
  }

  private int stock(String itemId) {
    return jdbc().queryForObject("SELECT qty FROM inventory WHERE itemid = ?", Integer.class, itemId);
  }

  private void setStock(String itemId, int quantity) {
    jdbc().update("UPDATE inventory SET qty = ? WHERE itemid = ?", quantity, itemId);
  }

  private int savedOrders() {
    return jdbc().queryForObject("SELECT COUNT(*) FROM orders", Integer.class);
  }

  private int savedLineItems() {
    return jdbc().queryForObject("SELECT COUNT(*) FROM lineitem", Integer.class);
  }

  /** Confirms the order; an exception is one of the ways an order can be refused. */
  private void tryToConfirm(Order order) {
    try {
      confirm(order);
    } catch (Exception refused) {
      // refused by throwing; the stored state is what the test checks
    }
  }

  @Test
  void completedOrderDeductsExactlyTheOrderedQuantities() throws Exception {
    confirm(orderFor("EST-1", 3, "EST-2", 2));

    assertThat(savedOrders()).isEqualTo(1);
    assertThat(stock("EST-1")).isEqualTo(10000 - 3);
    assertThat(stock("EST-2")).isEqualTo(10000 - 2);
    assertThat(stock("EST-3")).isEqualTo(10000);
  }

  @Test
  void orderForExactlyTheRemainingStockIsCompleted() throws Exception {
    setStock("EST-3", 2);

    confirm(orderFor("EST-3", 2));

    assertThat(savedOrders()).isEqualTo(1);
    assertThat(stock("EST-3")).isEqualTo(0);
  }

  @Test
  void orderExceedingStockIsRefused() {
    setStock("EST-4", 2);

    tryToConfirm(orderFor("EST-4", 3));

    assertThat(savedOrders()).as("saved orders").isEqualTo(0);
    assertThat(savedLineItems()).as("saved line items").isEqualTo(0);
    assertThat(stock("EST-4")).as("stock of EST-4").isEqualTo(2);
  }

  @Test
  void refusedOrderLeavesStockOfEveryLineUnchanged() {
    setStock("EST-6", 1);

    tryToConfirm(orderFor("EST-5", 1, "EST-6", 2));

    assertThat(savedOrders()).as("saved orders").isEqualTo(0);
    assertThat(stock("EST-5")).as("stock of EST-5 (enough stock)").isEqualTo(10000);
    assertThat(stock("EST-6")).as("stock of EST-6 (short)").isEqualTo(1);
  }
}
