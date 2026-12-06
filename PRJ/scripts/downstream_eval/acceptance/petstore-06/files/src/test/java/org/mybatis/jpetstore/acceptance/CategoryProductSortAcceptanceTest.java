package org.mybatis.jpetstore.acceptance;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;

import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Map;
import java.util.stream.Collectors;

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
import org.mybatis.jpetstore.domain.Product;
import org.mybatis.jpetstore.web.controllers.CatalogController;

/**
 * petstore-06: the category page lists its products sorted by name.
 */
@ExtendWith(SpringExtension.class)
@ContextConfiguration(locations = "file:src/main/webapp/WEB-INF/applicationContext.xml")
@DirtiesContext(classMode = DirtiesContext.ClassMode.AFTER_EACH_TEST_METHOD)
class CategoryProductSortAcceptanceTest {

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

  private List<Product> categoryPage(String categoryId) throws Exception {
    Map<String, Object> model = mvc(CatalogController.class)
        .perform(get("/catalog/viewCategory").param("categoryId", categoryId)).andReturn().getModelAndView()
        .getModel();
    return productsIn(model);
  }

  @Test
  void categoryPageListsProductsInNameOrder() throws Exception {
    for (String categoryId : new String[] { "FISH", "DOGS", "CATS", "REPTILES", "BIRDS" }) {
      List<String> names = categoryPage(categoryId).stream().map(Product::getName).collect(Collectors.toList());
      assertThat(names).as("product names on category page %s", categoryId)
          .isSortedAccordingTo(String.CASE_INSENSITIVE_ORDER);
    }
  }

  @Test
  void categoryPageStillListsEveryProductOfTheCategory() throws Exception {
    for (String categoryId : new String[] { "FISH", "DOGS", "CATS", "REPTILES", "BIRDS" }) {
      List<String> ids = categoryPage(categoryId).stream().map(Product::getProductId).collect(Collectors.toList());
      List<String> expected = jdbc().queryForList("SELECT productid FROM product WHERE category = ?", String.class,
          categoryId);
      assertThat(ids).as("products on category page %s", categoryId).containsExactlyInAnyOrderElementsOf(expected);
    }
  }

  @SuppressWarnings("unchecked")
  private static List<Product> productsIn(Map<String, Object> model) {
    Object named = model.get("productList");
    if (isProductList(named)) {
      return new ArrayList<>((Collection<Product>) named);
    }
    for (Object value : model.values()) {
      if (isProductList(value)) {
        return new ArrayList<>((Collection<Product>) value);
      }
    }
    throw new AssertionError("no product list in model: " + model.keySet());
  }

  private static boolean isProductList(Object value) {
    return value instanceof Collection && ((Collection<?>) value).stream().allMatch(Product.class::isInstance);
  }
}
